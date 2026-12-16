"""No real portal or browser. Exercise the registered callback and an encrypted vault."""
import asyncio
import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from haven import portal
from haven.contracts import MemberCreate
from haven.db.backup import _rows
from haven.db.testing import accept_consent, temp_vault
from haven.errors import Forbidden, MemberLocked

REG = dict(id="river", name="River Test", client_id="public", offline=True,
           authorize="https://login.example.org/authorize", token="https://login.example.org/token",
           fhir="https://api.example.org/fhir")


@pytest.fixture
def connection(tmp_path):
    with temp_vault(encrypted=True) as v:
        accept_consent(v)
        mid = v.create_member(MemberCreate(name="River", birth_date="1980-01-03")).id
        path = tmp_path / "providers.json"
        path.write_text(json.dumps([REG]))
        c = portal.Connections(v, path)
        yield c, mid, c.portals["river"]


def bundle(subject="Patient/p1", **fields):
    obs = dict(id="o1", resourceType="Observation", status="final", subject={"reference": subject},
               category=[{"coding": [{"code": "laboratory"}]}], effectiveDateTime="2026-07-01",
               code={"text": "Ferritin", "coding": [{"system": "http://loinc.org", "code": "2276-4"}]},
               valueQuantity={"value": 39, "unit": "ng/mL"})
    return dict(resourceType="Bundle", type="searchset", entry=[{"resource": obs}], **fields)


async def test_authentication_and_refresh(connection, monkeypatch, caplog):
    c, mid, p = connection
    v = c.vault
    requests, login = [], {}
    port = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    address = port.sockets[0].getsockname()
    port.close()
    monkeypatch.setattr(portal, "CALLBACK", f"127.0.0.1:{address[1]}")

    async def browser(auth_url):
        login.update(parse_qs(urlsplit(auth_url).query))
        for state, status in [("wrong", 400), (login["state"][0], 200)]:
            async with httpx.AsyncClient(trust_env=False) as client:
                response = await client.get(p.redirect, params={"state": state, "code": "test"})
                assert response.status_code == status

    async def transport(self, request):
        requests.append(request)
        if str(request.url) == p.token:
            data = parse_qs(request.content.decode())
            if "code" in data:
                pkce = hashlib.sha256(data["code_verifier"][0].encode()).digest()
                assert login["code_challenge"] == [base64.urlsafe_b64encode(pkce).decode().rstrip("=")]
                assert login["redirect_uri"] == [p.redirect]
                assert "offline_access" in login["scope"][0]
                refresh = "private-refresh"
            else:
                assert data["refresh_token"] == ["private-refresh"]
                refresh = "rotated-secret"
            body = dict(patient="p1", token_type="Bearer", access_token="secret-bearer", refresh_token=refresh)
        else:
            assert request.headers["Authorization"] == "Bearer secret-bearer"
            if request.url.path.endswith("/Patient/p1"):
                body = dict(resourceType="Patient", id="p1", name=[{"text": "River Test"}], birthDate="1980-01-03")
            else:
                body = bundle()
        return httpx.Response(200, json=body)

    monkeypatch.setattr(portal, "open_browser", browser)
    original = httpx.AsyncHTTPTransport.handle_async_request
    async def route(self, req):
        if req.url.host == "127.0.0.1":
            return await original(self, req)
        return await transport(self, req)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", route)
    try:
        await c.due()
        assert not requests
        await c.begin(mid, p, True)
        async with asyncio.timeout(5):
            while not (c.pending.get("identity") or c.pending.get("error")):
                await asyncio.sleep(.01)
        assert c.pending.get("identity") == {"name": "River Test", "birth": "1980-01-03"}
        assert not v.member_records(mid) and not c.stored(mid)
        await c.confirm(mid, p, c.pending["nonce"])
        assert c.status(mid)["portals"][0]["added"] == 1
        assert v.member_records(mid)[0].value_num == 39
        await c.due()
        assert len(requests) == 3
        old = c.stored(mid)[p.id]
        old["next"] = 0
        c.save(mid, p.id, old)
        v.set_lock(mid, "29851")
        v.lock_again(mid)
        await c.due()
        with pytest.raises(MemberLocked):
            c.status(mid)
        assert len(requests) == 3
        v.unlock(mid, "29851")
        await c.due()
        assert len(requests) == 5
        assert len(v.member_records(mid)) == 1 and c.status(mid)["portals"][0]["added"] == 0
        assert c.stored(mid)[p.id]["refresh"] == "rotated-secret"
        public = json.dumps(c.status(mid)) + caplog.text + b"".join(_rows(v, "meta")).decode()
        for sensitive in ("private-refresh", "rotated-secret", "secret-bearer", "portal:"):
            assert sensitive not in public
        c.save(mid, p.id, None)
        await c.due()
        assert not c.stored(mid) and len(requests) == 5
    finally:
        await c.aclose()


async def test_fhir_host_case_in_absolute_references_and_page_links(connection, monkeypatch):
    c, mid, _ = connection
    # A directory and the site's own links can use different DNS casing.
    p = portal.Portal(**{**REG, "fhir": "https://API.EXAMPLE.ORG/Region_1/FHIR/R4"})
    c.portals[p.id] = p
    base = "https://api.example.org/Region_1/FHIR/R4"
    next_link = base + "/Observation?cursor=AbC"
    pages = [bundle(base + "/Patient/p1", link=[dict(relation="next", url=next_link)]), bundle()]
    pages[1]["entry"][0]["resource"]["id"] = "o2"
    pages[1]["entry"][0]["resource"]["effectiveDateTime"] = "2025-02-01"
    hits = []

    async def read(endpoint, access):
        hits.append(endpoint)
        return pages[len(hits) - 1]

    monkeypatch.setattr(portal, "read", read)
    c.save(mid, p.id, dict(patient="p1", session="s", config=p.fingerprint))
    await c.sync(mid, p, access="ephemeral")
    assert len(hits) == 2 and hits[1] == next_link
    assert not c.status(mid)["portals"][0]["error"]
    assert len(c.vault.member_records(mid)) == 2


@pytest.mark.parametrize("page", [
    bundle("Patient/other"), bundle(link=[dict(relation="next", url="https://other.example.org/Observation")]),
    bundle(link=[dict(relation="next", url="https://api.example.org/fhir/Patient")]),
    bundle("https://API.EXAMPLE.ORG/fhir/Patient/P1"),
    bundle("https://API.EXAMPLE.ORG/FHIR/Patient/p1"),
    bundle(link=[dict(relation="next", url="https://API.EXAMPLE.ORG/FHIR/Observation")]),
    bundle(link=[dict(relation="next", url="https://API.EXAMPLE.ORG:444/fhir/Observation")]),
    bundle(link=[dict(relation="next", url="https://someone@API.EXAMPLE.ORG/fhir/Observation")]),
    bundle(link=[dict(relation="next", url="https://API.EXAMPLE.ORG.other.example/fhir/Observation")]),
])
async def test_wrong_patient_or_untrusted_page(connection, monkeypatch, page):
    c, mid, p = connection
    hits = []
    async def read(endpoint, access):
        hits.append(endpoint)
        return page
    monkeypatch.setattr(portal, "read", read)
    c.save(mid, p.id, dict(patient="p1", session="s", config=p.fingerprint))
    await c.sync(mid, p, access="ephemeral")
    assert len(hits) == 1 and c.status(mid)["portals"][0]["error"]
    assert not c.vault.member_records(mid)


async def test_revocation_and_archive(connection, monkeypatch):
    c, mid, p = connection
    calls = []
    async def revoked(*args, **kw):
        calls.append(1)
        raise portal.Reconnect
    monkeypatch.setattr(portal, "exchange", revoked)
    c.save(mid, p.id, dict(patient="p1", session="s", config=p.fingerprint, refresh="secret"))
    await c.due()
    assert not c.stored(mid)[p.id]["refresh"] and calls == [1]
    c.vault.delete_member(mid)
    assert not c.stored(mid)
    with pytest.raises(Forbidden):
        c.status(mid)


def test_invalid_registry(tmp_path):
    with pytest.raises(ValueError):
        portal.Portal(**{**REG, "token": "http://insecure.example.org"})
    with pytest.raises(TypeError):
        portal.Portal(**REG, client_secret="forbidden")
    assert "offline_access" not in portal.Portal(**REG).login_url("state", "v", False)


async def test_disconnect_during_sync(connection, monkeypatch):
    c, mid, p = connection
    c.save(mid, p.id, dict(patient="p1", session="s", config=p.fingerprint, refresh="old"))

    async def interrupted(*args):
        c.save(mid, p.id, None)
        return bundle()
    monkeypatch.setattr(portal, "read", interrupted)
    with pytest.raises(portal.Conflict):
        await c.sync(mid, p, access="ephemeral")
    assert not c.stored(mid) and not c.vault.member_records(mid)


async def test_unavailable_credentials_do_not_travel(connection, monkeypatch):
    c, mid, p = connection
    calls = []
    async def unexpected(*args, **kwargs):
        calls.append(1)
        raise AssertionError
    monkeypatch.setattr(portal, "request", unexpected)
    grant = dict(patient="p1", session="s", config=p.fingerprint, refresh="secret")
    c.save(mid, p.id, grant)
    c.vault.set_meta("consent_accepted_at", None)
    with pytest.raises(Forbidden):
        await c.sync(mid, p)
    accept_consent(c.vault)
    c.portals[p.id] = portal.Portal(**{**REG, "token": "https://new.example.org/token"})
    await c.due()
    assert not calls and not c.status(mid)["portals"][0]["automatic"]


async def test_one_time_import_and_identity_check(connection, monkeypatch):
    c, mid, p = connection
    async def authorize(*args):
        return dict(patient="p1", access_token="temporary", refresh_token="unsolicited")

    birth = "1970-05-01"
    async def read(endpoint, access):
        if "/Patient/" in endpoint:
            return dict(resourceType="Patient", id="p1", name=[{"text": "River Test"}], birthDate=birth)
        return bundle()

    monkeypatch.setattr(portal, "authorize", authorize)
    monkeypatch.setattr(portal, "read", read)
    try:
        await c.begin(mid, p, False)
        await asyncio.sleep(0)
        assert "Birth dates differ" in c.pending["error"]
        with pytest.raises(portal.Conflict):
            await c.confirm(mid, p, c.pending["nonce"])
        assert not c.stored(mid)
        birth = "1980-01-03"
        await c.begin(mid, p, False)
        await asyncio.sleep(0)
        assert not c.status(mid)["portals"][0]["can_refresh"]
        await c.confirm(mid, p, c.pending["nonce"])
        assert len(c.vault.member_records(mid)) == 1
        assert not c.stored(mid)[p.id].get("refresh")
        assert "patient" not in c.stored(mid)[p.id]
    finally:
        await c.aclose()


@pytest.mark.parametrize("severity", ["warning", "information", "error", "fatal"])
async def test_search_notice_is_not_a_skipped_lab(connection, monkeypatch, severity):
    c, mid, p = connection
    page = bundle()
    page["entry"].append({"resource": {"resourceType": "OperationOutcome", "issue": [
        {"severity": severity, "code": "processing", "diagnostics": "private-message"}
    ]}})

    async def read(*args):
        return page

    monkeypatch.setattr(portal, "read", read)
    c.save(mid, p.id, dict(patient="p1", session="s", config=p.fingerprint))
    await c.sync(mid, p, access="ephemeral")
    status = c.status(mid)["portals"][0]
    if severity in ("error", "fatal"):
        assert status["error"] and not c.vault.member_records(mid)
    else:
        assert status["warning"] == (severity == "warning")
        assert status["added"] == 1 and status["skipped"] == 0
    assert "private-message" not in json.dumps([status, c.stored(mid)])


def test_epic_registration_is_pinned():
    registration = "https://login.example.org/register"
    for bad in ("http://login.example.org/register", "https://other.example.org/register",
                REG["token"], "https://LOGIN.EXAMPLE.ORG/token", "https://LOGIN.EXAMPLE.ORG/authorize",
                registration + "#foo", registration + "/../other"):
        with pytest.raises(ValueError):
            portal.Portal(**REG, epic_registration=bad)
    with pytest.raises(ValueError):
        portal.Portal(**{**REG, "offline": False}, epic_registration=registration)
    p = portal.Portal(**REG, epic_registration=registration)
    mixed = portal.Portal(**REG, epic_registration="https://LOGIN.EXAMPLE.ORG/register")
    assert mixed.epic_registration == "https://LOGIN.EXAMPLE.ORG/register"
    ordinary = portal.Portal(**REG)
    assert p.fingerprint != ordinary.fingerprint
    assert p.valid_id("a" * 160) and not ordinary.valid_id("a" * 160)
    assert not any(p.valid_id(x) for x in ("", "..", "../p", "a?b", "%2f", "a" * 1025))


async def test_native_epic_access(connection, monkeypatch, caplog):
    """Verify the public registration, signed requests, local boundaries and revocation."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    c, mid, old = connection
    p = portal.Portal(**REG, epic_registration="https://login.example.org/register")
    c.portals[p.id] = p
    jwks = []
    nonces = set()
    patients = ["p1", "p1", "wrong"]
    reads = []

    async def login(portal_config, background, check):
        assert portal_config == p and background
        check()
        return dict(access_token="initial-only", patient="p1", refresh_token="unsolicited")

    def decode(value):
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    async def route(self, req):
        if str(req.url) == p.epic_registration:
            assert req.headers["Authorization"] == "Bearer initial-only" and not jwks
            data = json.loads(req.content)
            assert data["software_id"] == p.client_id
            key, = data["jwks"]["keys"]
            assert set(key) == {"kty", "n", "e", "alg", "kid", "use"}
            assert key["kty"] == "RSA" and key["alg"] == "RS256"
            jwks.append(key)
            return httpx.Response(201, json={**data, "client_id": "device-id",
                                             "grant_types": [portal.epic.JWT_GRANT]})
        if str(req.url) == p.token:
            form = parse_qs(req.content.decode())
            assert set(form) == {"client_id", "grant_type", "assertion"}
            assert form["client_id"] == ["device-id"] and form["grant_type"] == [portal.epic.JWT_GRANT]
            header, payload, sig = form["assertion"][0].split(".")
            key = jwks[0]
            assert json.loads(decode(header)) == dict(typ="JWT", alg="RS256", kid=key["kid"])
            public = rsa.RSAPublicNumbers(*(int.from_bytes(decode(key[field]), "big") for field in ("e", "n")))
            public.public_key().verify(decode(sig), (header + "." + payload).encode(), padding.PKCS1v15(),
                                       hashes.SHA256())
            claims = json.loads(decode(payload))
            assert claims["iss"] == claims["sub"] == "device-id" and claims["aud"] == p.token
            assert claims["nbf"] == claims["iat"] and 0 < claims["exp"] - claims["iat"] <= 300
            assert claims["jti"] not in nonces
            nonces.add(claims["jti"])
            return httpx.Response(200, json=dict(access_token="labs-only", token_type="Bearer",
                                                 patient=patients.pop(0), refresh_token="ignore-me"))
        assert req.headers["Authorization"] == "Bearer labs-only"
        reads.append(req.url.path)
        if req.url.path.endswith("/Patient/p1"):
            return httpx.Response(200, json=dict(resourceType="Patient", id="p1", name=[dict(text="River")]))
        assert req.url.path.endswith("/Observation")
        data = bundle()
        data["entry"][0]["resource"]["id"] = "a" * 130
        return httpx.Response(200, json=data)

    monkeypatch.setattr(portal, "authorize", login)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", route)
    try:
        with pytest.raises(portal.BadRequest):
            await c.begin(mid, p, False)
        assert not jwks and not c.pending
        await c.begin(mid, p, True)
        async with asyncio.timeout(5):
            while not (c.pending.get("identity") or c.pending.get("error")):
                await asyncio.sleep(.01)
        assert c.status(mid)["portals"][0]["can_refresh"] and len(reads) == 1
        assert not c.stored(mid) and not c.vault.member_records(mid)
        await c.confirm(mid, p, c.pending["nonce"])
        grant = c.stored(mid)[p.id]
        assert not grant["refresh"] and c.status(mid)["portals"][0]["automatic"]
        assert len(c.vault.member_records(mid)) == 1
        grant["next"] = 0
        c.save(mid, p.id, grant)
        await c.due()
        assert len(reads) == 3 and len(c.vault.member_records(mid)) == 1
        assert len(jwks) == 1 and len(nonces) == 2
        public = json.dumps(c.status(mid)) + caplog.text + b"".join(_rows(c.vault, "meta")).decode()
        for secret in ("initial-only", "labs-only", "ignore-me", "device-id", grant["device"]["private"]):
            assert secret not in public
        c.portals[p.id] = old
        assert not c.status(mid)["portals"][0]["automatic"]
        c.portals[p.id] = p
        await c.sync(mid, p)  # An assertion returning another patient must stop the connection.
        assert len(nonces) == 3 and len(reads) == 3 and not patients
        assert not c.stored(mid)[p.id]["device"] and "patient" not in c.stored(mid)[p.id]
        assert not c.status(mid)["portals"][0]["automatic"]
    finally:
        await c.aclose()
