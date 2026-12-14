"""HTTPS returns use the authenticated shell, never a web page or an HTTP redirect server."""
import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from haven import portal
from haven.app import create_app
from haven.contracts import MemberCreate
from haven.db.testing import accept_consent, temp_vault
from haven.errors import Conflict, MemberLocked
from haven.testing import FakeModelManager

CONFIG = dict(id="clinic-one", name="Test clinic", client_id="public-client",
              fhir="https://clinic.example.org/fhir", authorize="https://clinic.example.org/authorize",
              token="https://clinic.example.org/token", callback_host="connect.example.org")


def test_mac_callback_api(monkeypatch, caplog):
    with temp_vault(encrypted=True) as vault:
        accept_consent(vault)
        mid = vault.create_member(MemberCreate(name="Example")).id
        (vault.home / "providers.json").write_text(json.dumps([CONFIG]))
        app = create_app(vault.home, vault=vault, model_manager=FakeModelManager(), specialists=[],
                         token="test-token", shell_secret="native-test-only")
        shell = {"X-Haven-Shell": "native-test-only"}
        path = f"/api/portals/{mid}/clinic-one"
        native = "/api/portals/native"
        calls = []

        async def exchange(p, **data):
            calls.append(data)
            return {"access_token": "private-token", "patient": "patient1"}

        async def read(endpoint, access):
            assert access == "private-token"
            return {"resourceType": "Patient", "id": "patient1", "name": [{"text": "Example"}]}

        monkeypatch.setattr(portal, "exchange", exchange)
        monkeypatch.setattr(portal, "read", read)
        with TestClient(app, headers={"X-Haven-Token": "test-token"}) as client:
            start = client.post(path, json={"action": "start"}).json()
            status = start["portals"][0]
            assert status["native_callback"] and "redirect_uri" not in str(start)
            nonce = status["pending"]
            launch = {"action": "launch", "nonce": nonce}
            assert client.post(native, json=launch).status_code == 403
            assert client.post(native, json={**launch, "nonce": "old"}, headers=shell).status_code == 409
            details = client.post(native, json=launch, headers=shell).json()
            assert client.post(native, json=launch, headers=shell).status_code == 409
            address = details["redirect"]
            assert address == "https://connect.example.org/callback/clinic-one"
            query = parse_qs(urlsplit(details["url"]).query)
            assert query["redirect_uri"] == [address] and query["code_challenge_method"] == ["S256"]
            state = query["state"][0]
            answer = f"?code=private-code&state={state}"
            complete = dict(nonce=nonce, action="complete", callback=address + answer)
            assert client.post(native, json=complete).status_code == 403
            for bad in (address.replace("https:", "http:") + answer,
                        address.replace("connect.", "untrusted.") + answer, address + "-two" + answer,
                        address + answer + "#fragment", address + answer + "&state=wrong",
                        address + "?state=wrong&code=private-code"):
                r = client.post(native, headers=shell, json={**complete, "callback": bad})
                assert r.status_code == 400 and "private-code" not in r.text
            assert not calls
            assert client.post(native, json=complete, headers=shell).json() == {}
            assert client.post(native, json=complete, headers=shell).status_code == 409
            result = client.get("/api/portals/" + mid).json()
            assert result["portals"][0]["identity"]["name"] == "Example"
            assert len(calls) == 1 and calls[0]["redirect_uri"] == address
            pkce = hashlib.sha256(calls[0]["code_verifier"].encode()).digest()
            assert query["code_challenge"] == [base64.urlsafe_b64encode(pkce).decode().rstrip("=")]
            assert calls[0]["code"] == "private-code" and not vault.member_records(mid)
            for value in ("private-token", "private-code", calls[0]["code_verifier"], state):
                assert value not in caplog.text + str(result)
            client.post(path, json={"nonce": nonce, "action": "cancel"}).raise_for_status()

            # macOS may refuse a domain association before showing the browser.
            nonce = client.post(path, json={"action": "start"}).json()["portals"][0]["pending"]
            closed = {"action": "closed", "nonce": nonce}
            assert client.post(native, json=closed, headers=shell).status_code == 409
            client.post(native, json={**launch, "nonce": nonce}, headers=shell).raise_for_status()
            assert client.post(native, json=closed).status_code == 403
            assert client.post(native, json=closed, headers=shell).status_code == 200
            assert client.post(native, json=closed, headers=shell).status_code == 409
            failed = client.get("/api/portals/" + mid).json()["portals"][0]
            assert "Secure sign-in closed" in failed["error"] and not failed["identity"]
            assert len(calls) == 1 and not failed["connected"]
            client.post(path, json={"nonce": nonce, "action": "cancel"}).raise_for_status()


async def test_canceled_locked_or_expired_session_cannot_redeem(tmp_path):
    p = portal.Portal(**CONFIG)
    with temp_vault(encrypted=True) as v:
        accept_consent(v)
        mid = v.create_member(MemberCreate(name="Example")).id
        c = portal.Connections(v, tmp_path / "absent")
        try:
            await c.begin(mid, p, False)
            nonce = c.pending["nonce"]
            c.native_action("cancel", nonce, None)
            with pytest.raises(Conflict):
                c.native_action("launch", nonce, None)
            await c.begin(mid, p, False)
            nonce = c.pending["nonce"]
            v.set_lock(mid, "29851")
            v.lock_again(mid)
            with pytest.raises(MemberLocked):
                c.native_action("launch", nonce, None)
            v.unlock(mid, "29851")
            c.pending["native"].expires = 0
            with pytest.raises(Conflict):
                c.native_action("launch", nonce, None)
            assert not c.stored(mid)
        finally:
            await c.aclose()


@pytest.mark.parametrize("bad", ["error=access_denied&code=a", "code=a&code=b", "code=",
                                 "code=a&iss=https://another.example.org"])
async def test_denial_duplicate_code_and_wrong_issuer(bad):
    p = portal.Portal(**CONFIG)
    login = portal.NativeLogin(p, False)
    login.handle("launch", None)
    login.handle("complete", p.redirect + "?state=" + login.state + "&" + bad)
    with pytest.raises(portal.Reconnect):
        await login.authorize(lambda: None)


async def test_issuer_can_differ_from_the_fhir_audience(monkeypatch):
    p = portal.Portal(**CONFIG, issuer="https://clinic.example.org/oauth2")
    assert p.fingerprint != portal.Portal(**CONFIG).fingerprint

    async def exchange(provider, **fields):
        return fields["code"]

    monkeypatch.setattr(portal, "exchange", exchange)
    for issuer in (p.issuer, p.fhir):
        login = portal.NativeLogin(p, False)
        assert parse_qs(urlsplit(login.handle("launch", None)["url"]).query)["aud"] == [p.fhir]
        login.handle("complete", f"{p.redirect}?state={login.state}&code=example&iss={issuer}")
        if issuer == p.issuer:
            assert await login.authorize(lambda: None) == "example"
        else:
            with pytest.raises(portal.Reconnect):
                await login.authorize(lambda: None)


def test_only_dns_hosts_are_accepted():
    for value in ("", "localhost", "127.0.0.1", "login.example.org:9000", "login.example.org/",
                  "alias@login.example.org", "login.example.org?override=x", "a..org", "ftp://a.org"):
        with pytest.raises(ValueError):
            portal.Portal(**{**CONFIG, "callback_host": value})
