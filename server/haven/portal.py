"""Opt-in SMART standalone patient access. No web view, telemetry or cloud relay.

Only a local, pre-registered catalog can supply endpoints. Access tokens and
unconfirmed patient details live in memory only. Never log provider responses.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import secrets
import time
import urllib.parse as url
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

from haven import epic
from haven.contracts import now_iso
from haven.errors import BadRequest, Conflict, Forbidden
from haven.events import network
from haven.importers.fhir import map_resources

INTERVAL = 6 * 3600
CALLBACK = "127.0.0.1:48763"
ID = re.compile(r"[a-zA-Z0-9.-]{1,64}")
# Older Epic sites return longer USCDI identifiers. Keep the same path-safe alphabet.
EPIC_ID = re.compile(r"[a-zA-Z0-9.-]{1,1024}")


def _same_fhir_url(actual: str, expected: str) -> bool:
    """Fold only the ASCII host of a pinned HTTPS URL. Keep path and IDs exact."""
    if not isinstance(actual, str) or not actual.startswith("https://"):
        return False
    host, slash, path = actual.removeprefix("https://").partition("/")
    origin = url.urlsplit(expected)
    return (host.isascii() and host.lower() == origin.netloc.lower()
            and slash + path == origin.path)


@dataclass(frozen=True)
class Portal:
    id: str
    name: str
    client_id: str
    fhir: str
    authorize: str
    token: str
    offline: bool = False
    smart_version: int = 2
    epic_registration: str | None = None
    callback_host: str | None = None
    issuer: str | None = None

    def __post_init__(self):
        if (not re.fullmatch("[a-z][a-z0-9-]{1,40}", self.id) or not self.name.strip()
                or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,200}", self.client_id)
                or self.smart_version not in (1, 2) or not isinstance(self.offline, bool)):
            raise ValueError
        if self.callback_host is not None:
            labels = self.callback_host.split(".")
            if (len(self.callback_host) > 253 or len(labels) < 2 or not labels[-1].isalpha()
                    or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x) for x in labels)):
                raise ValueError
        endpoints = [self.fhir, self.authorize, self.token]
        if self.issuer is not None:
            endpoints.append(self.issuer)
        if self.epic_registration is not None:
            authority = url.urlsplit(self.epic_registration).netloc
            if (not self.offline or authority.lower() != url.urlsplit(self.token).netloc.lower()
                    or any(_same_fhir_url(self.epic_registration, endpoint) for endpoint in endpoints)):
                raise ValueError
            endpoints.append(self.epic_registration)
        for endpoint in endpoints:
            if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]+)?(?:/[a-zA-Z0-9._~-]+)*", endpoint):
                raise ValueError
            if set(endpoint.split("/")) & {".", ".."}:
                raise ValueError

    def valid_id(self, value):
        pattern = EPIC_ID if self.epic_registration else ID
        return isinstance(value, str) and value not in (".", "..") and pattern.fullmatch(value) is not None

    @property
    def redirect(self):
        if self.callback_host:
            return f"https://{self.callback_host}/callback/{self.id}"
        return f"http://{CALLBACK}/callback/{self.id}"

    @property
    def fingerprint(self):
        config = asdict(self)
        if not self.issuer:
            config.pop("issuer")
        if not self.callback_host:  # Keep pre-HTTPS grant fingerprints stable.
            config.pop("callback_host")
        if not self.epic_registration:
            config.pop("epic_registration")
        return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()

    def login_url(self, state, verifier, background):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        scopes = ("patient/Patient.r patient/Observation.rs" if self.smart_version == 2
                  else "patient/Patient.read patient/Observation.read")
        return self.authorize + "?" + url.urlencode({
            "response_type": "code", "client_id": self.client_id, "redirect_uri": self.redirect,
            "aud": self.fhir, "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            "scope": "launch/patient " + scopes + (" offline_access" if background else ""),
        })


def catalog(path: Path) -> dict[str, Portal]:
    entries = json.loads(path.read_bytes())
    if not isinstance(entries, list):
        raise ValueError
    portals = [Portal(**item) for item in entries]
    result = {p.id: p for p in portals}
    if len(result) != len(entries):
        raise ValueError
    return result


class Reconnect(Exception):
    """Stop polling until the patient reconnects."""


# Kaiser NCAL can redirect an otherwise valid authorization to its generic 500
# page. This check is only made at the user's explicit request to sign in.
_KP_AUTH = "https://fhir.kp.org/service/ptnt_care/EpicEdiFhirRoutingSvc/v2014/esb-envlbl/326/oauth2/authorize"
_KP_START = "https://healthy.kaiserpermanente.org/fhircn/Authentication/OAuth/Start"


async def check_kaiser_sign_in(p: Portal, background: bool) -> None:
    """Detect a known outage without consuming the real browser login or using a member session."""
    if not p.callback_host or not _same_fhir_url(p.authorize, _KP_AUTH):
        return
    # Separate state and PKCE, never reused for the actual authentication.
    start = p.login_url(secrets.token_urlsafe(32), secrets.token_urlsafe(64), background)

    async def status(transport, address):
        network.count_outbound()
        response = await transport.handle_async_request(
            httpx.Request("GET", address, headers={"Accept": "text/html,application/xhtml+xml"})
        )
        try:
            return response.status_code, response.headers.get("location", "")
        finally:
            await response.aclose()

    try:
        async with asyncio.timeout(5), httpx.AsyncHTTPTransport(trust_env=False) as transport:
            code, location = await status(transport, start)
            # Only check this exact HTTPS handoff. Never follow arbitrary redirects,
            # forward cookies, request a callback, or read the sign-in page contents.
            target, _, query = location.partition("?")
            # The production redirect includes the explicit default port.
            allowed = (_KP_START, _KP_START.replace(".org/", ".org:443/"))
            if (code in (302, 303) and query and len(location) <= 8192
                    and any(_same_fhir_url(target, a) for a in allowed)):
                code, _ = await status(transport, _KP_START + "?" + query)
            if 500 <= code < 600:
                raise Conflict(
                    "Kaiser’s sign-in service is unavailable. You can import a health summary now or retry later.",
                    code="portal_unavailable",
                )
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, ValueError):
        # An inconclusive check should never prevent a normal browser sign-in.
        return


async def request(req: httpx.Request, *, token=False, registration=False):
    # A single transport exchange avoids redirect, cookie, proxy and URL logging
    # behavior of higher-level clients. Never include raw network errors in UI.
    network.count_outbound()
    async with asyncio.timeout(30), httpx.AsyncHTTPTransport(trust_env=False) as transport:
        response = await transport.handle_async_request(req)
        try:
            if response.status_code in (401, 403) or (token and response.status_code == 400):
                raise Reconnect
            if response.status_code != 200 and not (registration and response.status_code == 201):
                raise ValueError
            data = bytearray()
            async for piece in response.aiter_bytes():
                data.extend(piece)
                if len(data) > 8_000_000:
                    raise ValueError
            return json.loads(data)
        finally:
            await response.aclose()


async def exchange(p, **form):
    data = await request(httpx.Request("POST", p.token, data={"client_id": p.client_id, **form},
                                      headers={"Accept": "application/json"}), token=True)
    if not data.get("access_token") or data.get("token_type", "").lower() != "bearer":
        raise Reconnect
    return data


async def register_device(p, initial, check):
    """Redeem the single-use registrant token only at the pinned registration URL."""
    public, private = await asyncio.to_thread(epic.new_key)
    check()
    reply = await request(httpx.Request(
        "POST", p.epic_registration,
        headers={"Authorization": "Bearer " + initial["access_token"], "Accept": "application/json"},
        json={"software_id": p.client_id, "jwks": {"keys": [public]}},
    ), registration=True)
    client = reply.get("client_id")
    if (not isinstance(client, str) or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,200}", client)
            or client == p.client_id or reply.get("software_id", p.client_id) != p.client_id
            or ("grant_types" in reply and (not isinstance(reply["grant_types"], list)
                                           or epic.JWT_GRANT not in reply["grant_types"]))):
        raise Reconnect
    if "jwks" in reply:
        keys = reply["jwks"]["keys"]
        if not any(all(k.get(f) == public[f] for f in ("kty", "n", "e")) for k in keys):
            raise Reconnect
    return {"client_id": client, "kid": public["kid"], "private": private}


async def device_access(p, device, check, expected_patient):
    assertion = await asyncio.to_thread(epic.assertion, device, p.token)
    check()
    tokens = await exchange(p, client_id=device["client_id"], grant_type=epic.JWT_GRANT, assertion=assertion)
    if not tokens.get("patient") or (expected_patient is not None and tokens["patient"] != expected_patient):
        raise Reconnect
    return tokens


def renewable(grant):
    return bool(grant.get("refresh") or grant.get("device"))


async def read(endpoint, access):
    return await request(httpx.Request("GET", endpoint, headers={
        "Accept": "application/fhir+json", "Authorization": "Bearer " + access,
    }))


async def identify(p, data):
    patient = data["patient"]
    if not p.valid_id(patient):
        raise Reconnect
    record = await read(f"{p.fhir}/Patient/{patient}", data["access_token"])
    if record.get("resourceType") != "Patient" or record.get("id") != patient or record.get("modifierExtension"):
        raise Reconnect
    names = [n for n in record["name"] if n.get("use") not in ("old", "maiden")]
    name = next((n for n in names if n.get("use") == "official"), names[0])
    display = name.get("text") or " ".join([*name.get("given", []), name.get("family", "")])
    if not display.strip():
        raise Reconnect
    birth = record.get("birthDate")
    if birth and (not isinstance(birth, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", birth)):
        raise Reconnect
    return {"name": display.strip(), "birth": birth}


async def labs(p, patient, access, member, check):
    """Validate every page and every subject before making any results visible."""
    search = p.fhir + "/Observation"
    page = search + "?" + url.urlencode({"patient": patient, "category": "laboratory", "_count": 100})
    seen, resources, skipped = set(), {}, 0
    warning = False
    while page:
        check()
        if (page in seen or len(seen) >= 40 or not _same_fhir_url(page.split("?", 1)[0], search)
                or "#" in page or "\\" in page or len(page) > 8192):
            raise ValueError
        seen.add(page)
        bundle = await read(page, access)
        if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset":
            raise ValueError
        for item in bundle.get("entry", []):
            r = item["resource"]
            if r["resourceType"] == "OperationOutcome":
                # Search notices are not test results. Never retain their free text.
                severities = {i["severity"] for i in r["issue"]}
                if not severities or severities - {"warning", "information"}:
                    raise ValueError
                warning = warning or "warning" in severities
                continue
            if r["resourceType"] != "Observation" or not p.valid_id(r["id"]):
                raise Reconnect
            subject = r["subject"]["reference"]
            if subject != f"Patient/{patient}" and not _same_fhir_url(subject, f"{p.fhir}/Patient/{patient}"):
                raise Reconnect
            if r.get("status") != "final" or r.get("modifierExtension") or r.get("contained"):
                skipped += 1
                continue
            if r["id"] in resources and resources[r["id"]] != r:
                raise ValueError
            resources[r["id"]] = r
            if len(resources) > 4000:
                raise ValueError
        links = [l["url"] for l in bundle.get("link", []) if l.get("relation") == "next"]
        if len(links) > 1 or (links and not links[0]):
            raise ValueError
        page = url.urljoin(page, links[0]) if links else None
    result = map_resources(resources.values(), member_sex=member.sex, birth_date=member.birth_date)
    records = {}
    for draft in result.drafts:
        if draft.kind != "lab" or draft.held or not draft.occurred_at:
            skipped += 1
            continue
        draft.provider = draft.provider or p.name
        rec = draft.to_record(member_id=member.id, source="fhir", import_id=None)
        records[rec.dedupe_key] = rec
    return list(records.values()), skipped + result.skipped + result.excluded_results, warning


async def open_browser(address):
    proc = await asyncio.create_subprocess_exec("/usr/bin/open", address,
                                                stdout=asyncio.subprocess.DEVNULL,
                                                stderr=asyncio.subprocess.DEVNULL)
    if await proc.wait():
        raise OSError


async def authorize(p, background, check):
    """One short-lived IPv4 loopback listener. Only the system browser sees this URL."""
    if p.callback_host:
        raise Reconnect  # A failed native handoff must never fall back to HTTP.
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    received = asyncio.get_running_loop().create_future()

    async def respond(reader, writer):
        try:
            async with asyncio.timeout(5):
                head = (await reader.readuntil(b"\r\n\r\n")).decode("ascii").split("\r\n")
                method, target, _ = head[0].split()
                parts = url.urlsplit(target)
                args = url.parse_qs(parts.query, keep_blank_values=True, max_num_fields=20)
                valid = (not received.done() and method == "GET" and not parts.netloc and not parts.fragment
                         and parts.path == url.urlsplit(p.redirect).path and args.get("state") == [state]
                         and [h.lower() for h in head if h.lower().startswith("host:")] == ["host: " + CALLBACK])
                if valid:
                    received.set_result(args)
                status = b"200 OK" if valid else b"400 Bad Request"
                writer.write(b"HTTP/1.1 " + status + b"\r\nCache-Control: no-store\r\nConnection: close\r\n"
                             b"Content-Type: text/plain; charset=utf-8\r\nReferrer-Policy: no-referrer\r\n"
                             b"Content-Security-Policy: default-src 'none'\r\n\r\n"
                             b"Return to Haven to check your connection. You can close this tab.")
                await writer.drain()
        except (OSError, TimeoutError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            writer.close()

    check()
    server = await asyncio.start_server(respond, "127.0.0.1", int(CALLBACK.split(":")[1]), limit=16384)
    network.listen(CALLBACK)
    try:
        async with server, asyncio.timeout(300):
            await open_browser(p.login_url(state, verifier, background))
            args = await received
    finally:
        network.unlisten(CALLBACK)
    return await redeem(p, args, state, verifier, check)


async def redeem(p, args, state, verifier, check):
    if (args.get("state") != [state] or "error" in args
            or len(args.get("code", [])) != 1 or not args["code"][0]
            or ("iss" in args and args["iss"] != [p.issuer or p.fhir])):
        raise Reconnect
    check()
    return await exchange(p, grant_type="authorization_code", redirect_uri=p.redirect,
                          code=args["code"][0], code_verifier=verifier)


class SignInClosed(Exception):
    """The system authentication window ended without returning a usable URL."""


class NativeLogin:
    """One Mac authentication session. URLs are only exchanged with the native shell."""

    def __init__(self, p, background):
        self.portal = p
        self.state = secrets.token_urlsafe(32)
        self.verifier = secrets.token_urlsafe(64)
        self.login = p.login_url(self.state, self.verifier, background)
        self.received = asyncio.get_running_loop().create_future()
        self.expires = time.monotonic() + 300

    def handle(self, action, callback):
        if self.received.done() or time.monotonic() >= self.expires:
            raise Conflict("This sign-in expired. Please start again.")
        if action == "launch" and self.login and callback is None:
            login, self.login = self.login, None
            return {"url": login, "redirect": self.portal.redirect}
        if action == "closed" and self.login is None and callback is None:
            self.received.set_result(None)
            return {}
        if action != "complete" or self.login or not callback:
            raise Conflict("This sign-in is no longer waiting for a callback.")
        prefix = self.portal.redirect + "?"
        if (not callback.startswith(prefix) or "#" in callback or not callback.isascii()
                or any(ord(c) <= 32 or ord(c) == 127 for c in callback)):
            raise BadRequest("Unexpected sign-in address.")
        try:
            args = url.parse_qs(callback[len(prefix):], keep_blank_values=True, max_num_fields=20,
                                strict_parsing=True, errors="strict")
        except ValueError:
            raise BadRequest("Invalid sign-in response.") from None
        if args.get("state") != [self.state]:
            raise BadRequest("This response does not match the current sign-in.")
        self.received.set_result(args)
        return {}

    async def authorize(self, check):
        async with asyncio.timeout(max(0, self.expires - time.monotonic())):
            args = await self.received
        if args is None:
            raise SignInClosed
        return await redeem(self.portal, args, self.state, self.verifier, check)


class Connections:
    """One interactive login per Mac. Authorized profiles refresh independently."""

    def __init__(self, vault, path):
        self.vault = vault
        self.invalid = False
        self.portals = {}
        try:
            # Testers can override the bundled, reviewed public registrations locally.
            self.portals = catalog(path if path.exists() else Path(__file__).with_name("providers.json"))
        except (OSError, ValueError, TypeError, AttributeError):
            self.invalid = True
        self.pending = None
        self.login = None
        self.worker = None
        self.busy = set()

    def start(self):
        if self.portals:
            self.worker = asyncio.create_task(self.run())

    async def aclose(self):
        for task in (self.login, self.worker):
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        self.pending = None

    def member(self, mid):
        v = self.vault
        if not v.encrypted or not v.get_meta("consent_accepted_at"):
            raise Forbidden("Provider access requires an encrypted vault and your agreement.")
        v.check_access(mid)
        m = v.get_member(mid)
        if m.archived_at:
            raise Forbidden("This profile is archived.")
        return m

    def stored(self, mid):
        return json.loads(self.vault.get_meta("portal:" + mid) or "{}")

    def save(self, mid, pid, grant):
        self.member(mid)
        data = self.stored(mid)
        if grant:
            data[pid] = grant
        else:
            data.pop(pid, None)
        self.vault.set_meta("portal:" + mid, json.dumps(data) if data else None)

    def status(self, mid):
        self.member(mid)
        data = self.stored(mid)
        rows = []
        for pid in dict.fromkeys([*self.portals, *data]):
            p = self.portals.get(pid)
            g = data.get(pid, {})
            waiting = self.pending if self.pending and self.pending["key"] == (mid, pid) else {}
            valid = p and g.get("config") == p.fingerprint
            rows.append({
                "id": pid, "name": p.name if p else g["name"],
                "host": url.urlsplit(p.authorize).hostname if p else None,
                "offline": bool(p and p.offline), "connected": bool(g),
                "device_registration": bool(p and p.epic_registration),
                "native_callback": bool(p and p.callback_host),
                "automatic": bool(valid and renewable(g)),
                "last": g.get("last"), "added": g.get("added"), "skipped": g.get("skipped"),
                "warning": bool(g.get("warning")),
                "busy": (mid, pid) in self.busy,
                "error": waiting.get("error") or (g.get("error") if valid or not g else
                                                  "The provider configuration changed. Disconnect to remove access."),
                "pending": waiting.get("nonce"), "identity": waiting.get("identity"),
                "can_refresh": renewable(waiting),
            })
        return {"portals": rows, "invalid": self.invalid}

    async def begin(self, mid, p, background):
        self.member(mid)
        if self.pending or p.id in self.stored(mid) or (mid, p.id) in self.busy:
            raise Conflict("Finish the open sign-in or disconnect the existing account first.")
        if p.epic_registration and not background:
            raise BadRequest("Choose ongoing access before registering this Mac.")
        if background and not p.offline:
            raise BadRequest("This portal only supports one-time imports.")
        self.pending = {"key": (mid, p.id), "nonce": secrets.token_urlsafe(24)}
        if p.callback_host:
            self.pending["native"] = NativeLogin(p, background)
        self.login = asyncio.create_task(self.sign_in(mid, p, background, self.pending))

    def native_action(self, action, nonce, callback):
        s = self.pending
        if not s or s["nonce"] != nonce or "native" not in s:
            raise Conflict("Start a new sign-in in Haven.")
        mid, pid = s["key"]
        if action == "cancel":
            self.cancel(mid, pid, nonce)
            return {}
        self.member(mid)
        return s["native"].handle(action, callback)

    async def sign_in(self, mid, p, background, session):
        try:
            try:
                def check():
                    if session is not self.pending:
                        raise Reconnect
                    self.member(mid)

                if p.callback_host:
                    try:
                        tokens = await session["native"].authorize(check)
                    finally:
                        session.pop("native", None)
                else:
                    tokens = await authorize(p, background, check)
                check()
                device = None
                if p.epic_registration:
                    device = await register_device(p, tokens, check)
                    check()
                    tokens = await device_access(p, device, check, tokens.get("patient"))
                    check()
                identity = await identify(p, tokens)
                member = self.member(mid)
                if identity["birth"] and member.birth_date and identity["birth"] != member.birth_date:
                    session["error"] = "Birth dates differ. Check the profile and the portal account."
                else:
                    session.update(identity=identity, patient=tokens["patient"], access=tokens["access_token"],
                                   device=device, refresh=tokens.get("refresh_token") if background and not device else None)
                del tokens, device
            except SignInClosed:
                session["error"] = ("Secure sign-in closed before Haven could connect. "
                                    "Try again or add a report downloaded from your portal.")
            except Exception:
                session["error"] = "Sign-in didn’t finish. Check your portal permissions and try again."
            await asyncio.sleep(180)
        finally:
            if self.pending is session:
                self.pending = None
            session.clear()

    def cancel(self, mid, pid, nonce):
        s = self.pending
        if not s or s["key"] != (mid, pid) or s["nonce"] != nonce:
            raise Conflict("This sign-in ended. Please start again.")
        self.pending = None
        self.login.cancel()
        return s.copy()

    async def confirm(self, mid, p, nonce):
        member = self.member(mid)
        s = self.cancel(mid, p.id, nonce)
        if not s.get("identity") or (member.birth_date and s["identity"]["birth"]
                                     and s["identity"]["birth"] != member.birth_date):
            raise Conflict("Confirm the patient details first.")
        grant = dict(config=p.fingerprint, name=p.name, patient=s["patient"],
                     refresh=s["refresh"], device=s.get("device"), session=secrets.token_urlsafe(24))
        self.save(mid, p.id, grant)
        await self.sync(mid, p, access=s["access"])

    async def sync(self, mid, p, *, access=None):
        member = self.member(mid)
        key = (mid, p.id)
        grant = self.stored(mid).get(p.id)
        if not grant or grant["config"] != p.fingerprint or not (access or renewable(grant)):
            raise Conflict("Please reconnect this portal.")
        if key in self.busy:
            raise Conflict("Haven is already checking this portal.")

        def check():
            self.member(mid)
            if self.stored(mid).get(p.id, {}).get("session") != grant["session"]:
                raise Conflict("This portal has been disconnected.")

        self.busy.add(key)
        try:
            async with asyncio.timeout(100):
                if not access:
                    if p.epic_registration:
                        tokens = await device_access(p, grant["device"], check, grant["patient"])
                    else:
                        tokens = await exchange(p, grant_type="refresh_token", refresh_token=grant["refresh"])
                    check()
                    if tokens.get("patient", grant["patient"]) != grant["patient"]:
                        raise Reconnect
                    if not p.epic_registration and tokens.get("refresh_token"):
                        grant["refresh"] = tokens["refresh_token"]
                        self.save(mid, p.id, grant)
                    access = tokens["access_token"]
                records, skipped, warning = await labs(p, grant["patient"], access, member, check)
                check()
                added = self.vault.add_portal_results(mid, records)
                grant.update(added=added, skipped=skipped, warning=warning, last=now_iso(), error=None)
        except Reconnect:
            grant.update(refresh=None, device=None, error="Access changed. Disconnect and sign in again.")
        except Exception:
            grant["error"] = "Haven couldn’t finish this check. No results from it were saved."
        finally:
            self.busy.discard(key)
        check()
        grant["next"] = time.time() + INTERVAL
        if not renewable(grant):
            grant.pop("patient", None)
        self.save(mid, p.id, grant)

    async def due(self):
        for member in self.vault.list_members():
            mid = member.id
            if self.vault.is_locked(mid):
                continue
            for pid, g in self.stored(mid).items():
                p = self.portals.get(pid)
                if (p and renewable(g) and g.get("config") == p.fingerprint
                        and g.get("next", 0) <= time.time() and (mid, pid) not in self.busy):
                    with suppress(Conflict, Forbidden):
                        await self.sync(mid, p)

    async def run(self):
        while True:
            # A vault in the middle of a lock or restore may be unavailable.
            with suppress(Exception):
                if self.pending:
                    mid = self.pending["key"][0]
                    try:
                        self.member(mid)
                    except Exception:
                        self.pending = None
                        self.login.cancel()
                if self.vault.get_meta("consent_accepted_at"):
                    await self.due()
            await asyncio.sleep(60)
