"""Explicitly opt in to one potentially billable check of fictional excerpts."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.main import create_app  # noqa: E402
from app.provider import BASE  # noqa: E402

if sys.argv[1:] != ["--send-fictional-excerpts"] or os.getenv("CLAUSE_BASE_URL") != BASE:
    raise SystemExit(
        "Set CLAUSE_BASE_URL to the documented OpenAI endpoint and explicitly pass --send-fictional-excerpts."
    )
with TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp) / "live.db")) as c:
    folder = ROOT / "examples/D"
    files = {
        key: (f"v{i}.pdf", (folder / f"v{i}.pdf").read_bytes(), "application/pdf")
        for i, key in enumerate(("original", "revised"), 1)
    }
    res = c.post(
        "/api/comparisons",
        files=files,
        data={
            "mode": "assisted",
            "allow_external": "true",
            "requests_text": (folder / "requests.txt").read_text(),
        },
    )
    res.raise_for_status()
    r = res.json()
    print({k: r[k] for k in ("mode_used", "model", "tokens", "elapsed_ms", "warnings", "summary")})
    raise SystemExit(int(r["mode_used"] != "assisted"))
