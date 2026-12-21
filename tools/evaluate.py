"""Submit ordinary multipart inputs. No labels, existing history or paid calls."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.main import create_app  # noqa: E402


def run(output, mode="local"):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as d, TestClient(create_app(Path(d) / "eval.db")) as client:
        for key in "ABCDE":
            folder = ROOT / "examples" / key
            files = {
                field: (f"input-{n}.pdf", (folder / f"v{n}.pdf").read_bytes(), "application/pdf")
                for n, field in enumerate(("original", "revised"), 1)
            }
            response = client.post(
                "/api/comparisons",
                files=files,
                data={"requests_text": (folder / "requests.txt").read_text(), "mode": mode},
            )
            response.raise_for_status()
            result = client.get("/api/comparisons/" + response.json()["id"])
            result.raise_for_status()
            if result.json()["mode_used"] != mode:
                raise RuntimeError("Requested evaluation mode unavailable.")
            (output / f"{key}.json").write_bytes(result.content)
            print(key, result.json()["summary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["local", "semantic"], default="local")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output, args.mode)
