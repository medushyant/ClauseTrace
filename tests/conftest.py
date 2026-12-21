from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]


def pdf(*pages, lock=False):
    with pymupdf.open() as doc:
        for lines in pages:
            page = doc.new_page()
            for i, line in enumerate(lines):
                page.insert_text((50, 150 + i * 24), line, fontsize=9)
        if lock:
            return doc.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="dummy", owner_pw="test"
            )
        return doc.tobytes()


def sample(key="D"):
    folder = ROOT / "examples" / key
    return [(folder / f"v{i}.pdf").read_bytes() for i in (1, 2)], (
        folder / "requests.txt"
    ).read_text()


def post(client, pair, text="", names=("New Vendor.pdf", "Redraft 03.pdf"), **options):
    return client.post(
        "/api/comparisons",
        files={
            key: (name, data, "application/pdf")
            for key, data, name in zip(("original", "revised"), pair, names, strict=True)
        },
        data={"requests_text": text, **options},
    )


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CLAUSE_MINILM_DIR", raising=False)
    monkeypatch.delenv("CLAUSE_GEMINI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("CLAUSE_BASE_URL", raising=False)
    monkeypatch.delenv("CLAUSE_MAX_MIB", raising=False)
    monkeypatch.delenv("CLAUSE_MAX_PAGES", raising=False)


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as c:
        yield c
