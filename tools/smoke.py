"""Use a throwaway database, real HTTP and two independent server processes."""

import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def server(db, *, live=False, saved=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, CLAUSE_DB=str(db), OPENAI_API_KEY="")
    if not live:
        env.update(GEMINI_API_KEY="", CLAUSE_MINILM_DIR="")
    entry = (
        ["tools/serve.py"] if live else ["-m", "uvicorn", "app.main:app", "--log-level", "error"]
    )
    if live and saved:
        entry.append("--saved-key")
    process = subprocess.Popen(
        [
            sys.executable,
            *entry,
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env=env,
    )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15) as c:
            for _ in range(80):
                try:
                    if c.get("/api/health").is_success:
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Server did not start")
            yield c
    finally:
        process.terminate()
        process.wait(timeout=10)


def run():
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / "restart.sqlite3"
        with server(db) as c:
            assert 'id="root"' in c.get("/").text
            assert c.get("/docs").is_success and c.get("/vendor/swagger-ui-bundle.js").is_success
            data = next(s for s in c.get("/api/examples").json() if s["id"] == "D")
            files = {
                k: (f"v{i}.pdf", c.get(f"/api/examples/D/v{i}").content, "application/pdf")
                for i, k in enumerate(("original", "revised"), 1)
            }
            text = data["requests_text"]
            paths = []
            for n in (30, 25):
                response = c.post(
                    "/api/comparisons",
                    files=files,
                    data={
                        "requests_text": text.replace(
                            "30 calendar days after", f"{n} calendar days after"
                        )
                    },
                )
                assert response.status_code == 201
                r = response.json()
                assert r["summary"]["implemented"] == (1 if n == 30 else 2)
                assert r["summary"]["unexpected"] == 2
                paths.append("/api/comparisons/" + r["id"])
                print("Payment target", n, r["summary"])
            assert paths[0] != paths[1]
            note = {
                "target_kind": "request",
                "target_id": 2,
                "decision": "deferred",
                "note": "Revisit the invoice deadline.",
            }
            assert c.post(paths[0] + "/reviews", json=note).status_code == 201
            saved = [c.get(path).json() for path in paths]
        with server(db) as c:
            assert saved == [c.get(path).json() for path in paths]
            assert saved[0]["reviews"][0]["note"] == note["note"] and not saved[1]["reviews"]
            for path in paths:
                assert c.delete(path).status_code == 204 and c.get(path).status_code == 404
            assert c.get("/api/comparisons").json() == []
            print("Restart, immutable snapshots, note and deletion passed.")


if __name__ == "__main__":
    run()
