"""Run the built UI and real API on a disposable synthetic family vault. See make test-review."""
import os
import secrets
import subprocess
import threading
from pathlib import Path

import uvicorn

from haven.app import create_app
from haven.cli import _bind
from haven.db.demo import seed
from haven.db.testing import accept_consent, temp_vault
from haven.testing import FakeModelManager


def run_ui(app, script):
    with _bind(0) as sock:
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            subprocess.run(
                ["node", script], cwd=Path(__file__).parent, check=True, timeout=180,
                env={**os.environ, "REVIEW_PORT": str(sock.getsockname()[1]), "REVIEW_TOKEN": app.state.services.token},
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def main():
    from haven.sample import sample_app

    with sample_app() as app:
        run_ui(app, "sample.mjs")
    with temp_vault() as vault:
        os.environ["HAVEN_HOME"] = str(vault.home)
        accept_consent(vault)
        vault.set_meta("onboarding_done", "1")
        seed(vault)
        app = create_app(vault.home, token=secrets.token_urlsafe(32), vault=vault,
                         model_manager=FakeModelManager(), specialists=[])
        run_ui(app, "review.mjs")


if __name__ == "__main__":
    main()
