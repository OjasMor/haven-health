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


@pytest.mark.parametrize("page", [
    bundle("Patient/other"), bundle(link=[dict(relation="next", url="https://other.example.org/Observation")]),
    bundle(link=[dict(relation="next", url="https://api.example.org/fhir/Patient")]),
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
