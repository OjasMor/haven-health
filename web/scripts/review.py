"""Run the built UI and real API on a disposable synthetic family vault. See make test-review."""
import json
import os
import secrets
import subprocess
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import uvicorn

from haven.app import create_app
from haven.cli import _bind
from haven.db.demo import seed
from haven.db.testing import accept_consent, temp_vault
from haven.testing import FakeModelManager


@contextmanager
def running(app, label="REVIEW"):
    with _bind(0) as sock:
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            yield {label + "_PORT": str(sock.getsockname()[1]), label + "_TOKEN": app.state.services.token}
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def run_ui(app, script, **extra):
    with running(app) as env:
        subprocess.run(
            ["node", script], cwd=Path(__file__).parent, check=True, timeout=180,
            env={**os.environ, **env, **extra},
        )


def main():
    from haven.sample import sample_app

    # Pin the fictional collection dates asserted in sample.mjs. Normal tours roll forward.
    with sample_app(today=date(2026, 12, 12)) as app, temp_vault(encrypted=True) as empty:
        other = create_app(empty.home, vault=empty, model_manager=FakeModelManager(), specialists=[])
        with running(other, "NEIGHBOR") as env:
            run_ui(app, "sample.mjs", **env)
    with temp_vault() as vault:
        os.environ["HAVEN_HOME"] = str(vault.home)
        accept_consent(vault)
        vault.set_meta("onboarding_done", "1")
        seed(vault)
        app = create_app(vault.home, token=secrets.token_urlsafe(32), vault=vault,
                         model_manager=FakeModelManager(), specialists=[])
        run_ui(app, "review.mjs")
    provider_review()


def provider_review():
    """All provider traffic is replaced at the network boundary, never in the UI."""
    from unittest.mock import patch
    from haven import portal
    from haven.contracts import MemberCreate

    async def fake(req, **kwargs):
        assert req.url.host == "river.example.org"
        if req.url.path == "/register":
            assert req.headers["Authorization"] == "Bearer access"
            return {"client_id": "test-device"}
        if req.method == "POST":
            if b"grant_type=authorization_code" in req.content:
                assert b"code_verifier=" in req.content and b"code=sample-test" in req.content
                return {"token_type": "Bearer", "access_token": "access", "patient": "demo1"}
            return {"token_type": "Bearer", "access_token": "renewed", "patient": "demo1"}
        if req.url.path.endswith("/Patient/demo1"):
            return {"resourceType": "Patient", "id": "demo1", "birthDate": "1986-04-12",
                    "name": [{"text": "Elena Rivera"}]}
        assert req.url.path.endswith("/Observation")
        return {"resourceType": "Bundle", "type": "searchset", "entry": [{"resource": {
            "resourceType": "Observation", "id": "lab1", "status": "final",
            "category": [{"coding": [{"code": "laboratory"}]}],
            "subject": {"reference": "Patient/demo1"}, "effectiveDateTime": "2026-07-01",
            "code": {"text": "Ferritin"}, "valueQuantity": {"value": 39, "unit": "ng/mL"},
        }}, {"resource": {"resourceType": "OperationOutcome", "issue": [
            {"severity": "warning", "code": "processing"}
        ]}}]}

    with temp_vault(encrypted=True) as v, patch.object(portal, "request", fake):
        os.environ["HAVEN_HOME"] = str(v.home)
        accept_consent(v)
        v.set_meta("onboarding_done", "1")
        v.create_member(MemberCreate(name="Elena Rivera", birth_date="1986-04-12"))
        host = "https://river.example.org"
        (v.home / "providers.json").write_text(json.dumps([
            dict(id="river", name="River Clinic · Test portal", client_id="public", offline=True,
                 fhir=host + "/fhir", authorize=host + "/authorize", token=host + "/token",
                 epic_registration=host + "/register", callback_host="connect.example.org")]))
        app = create_app(v.home, vault=v, model_manager=FakeModelManager(),
                         shell_secret=secrets.token_urlsafe(), specialists=[])
        run_ui(app, "portals.mjs", REVIEW_SHELL=app.state.services.shell_secret)


if __name__ == "__main__":
    main()
