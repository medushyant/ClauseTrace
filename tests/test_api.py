import socket
import sqlite3

import pymupdf
import pytest
from conftest import pdf, post, sample
from fastapi.testclient import TestClient

from app.main import create_app


def test_real_offline(monkeypatch, client):
    def forbid(*args, **kwargs):
        raise AssertionError("Network attempted")

    monkeypatch.setattr(socket.socket, "connect", forbid)
    assert client.get("/api/health").json()["local"]
    examples = client.get("/api/examples").json()
    assert len(examples) == 5 and all(set(x) == {"id", "name", "requests_text"} for x in examples)
    assert client.get("/api/examples/answer/v2").status_code == 404
    files = [client.get("/api/examples/D/" + v).content for v in ("v1", "v2")]
    r = post(client, files, sample()[1], names=("../../alpha.abc", "C:\\Users\\draft.bin"))
    assert r.status_code == 201 and r.json()["names"] == ["alpha.abc", "draft.bin"]
    assert r.json()["mode_used"] == "local" and r.json()["summary"]["implemented"] == 1
    assert client.get("/docs").status_code == 200
    assert "/api/comparisons" in client.get("/openapi.json").json()["paths"]


def test_persist_review_restart_and_delete(client, tmp_path):
    first = post(client, *sample()).json()
    path = "/api/comparisons/" + first["id"]
    assert not client.get("/api/comparisons").json()[0].get("findings")
    data = {
        "target_kind": "request",
        "target_id": 2,
        "decision": "disputed",
        "note": "Check this term.",
    }
    assert client.post(path + "/reviews", json=data).status_code == 201
    assert client.post(path + "/reviews", json=dict(data, target_id=0)).status_code == 422
    assert client.post(path + "/reviews", json=dict(data, note="z" * 1001)).status_code == 422
    assert client.post(path + "/reviews", json=dict(data, decision="confirmed")).status_code == 201
    with TestClient(create_app(tmp_path / "test.db")) as restarted:
        result = restarted.get(path).json()
        assert result["requests"] == first["requests"] and len(result["reviews"]) == 2
        assert restarted.delete(path).status_code == 204
    assert client.get(path).status_code == 404 and client.delete(path).status_code == 404
    with sqlite3.connect(tmp_path / "test.db") as db:
        assert db.execute("select count(*) from reviews").fetchone()[0] == 0


@pytest.mark.parametrize(
    ("bad", "status"),
    [
        (b"", 422),
        (b"ordinary text", 415),
        (b"%PDF-junk", 422),
        (b"x" * (10 * 1024 * 1024 + 1), 413),
    ],
)
def test_upload_error(client, bad, status):
    response = post(client, [sample()[0][0], bad])
    assert response.status_code == status and response.json()["field"] == "revised"
    assert response.json()["action"] and client.get("/api/comparisons").json() == []


def test_encrypted_blank_image_only_mixed_too_many(client):
    a = sample()[0][0]
    with pymupdf.open() as doc:
        img = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 10, 10), False)
        img.clear_with(0)
        doc.new_page().insert_image((0, 0, 100, 100), pixmap=img)
        scan = doc.tobytes()
    for blob in (
        pdf(["Encrypted example"], lock=True),
        pdf([]),
        scan,
        pdf(*([["Valid text"]] * 21)),
    ):
        assert post(client, [a, blob]).status_code == 422
    mixed = post(client, [a, pdf(["1. Clause", "The parties agree."], [])])
    assert "page 2" in mixed.json()["message"]


def test_duplicate_and_validation(client):
    pair, text = sample()
    assert post(client, pair, text).json()["id"] != post(client, pair, text).json()["id"]
    assert post(client, pair, "hi\n" * 41).status_code == 422
    assert post(client, pair, "a" * 8001).status_code == 422
    assert client.get("/api/comparisons?limit=1000").status_code == 422
    assert client.post("/api/comparisons").status_code == 422
    assert post(client, pair, mode="assisted", allow_external="true").status_code == 409
    assert (
        client.post("/api/comparisons", headers={"origin": "https://outside.example"}).status_code
        == 403
    )
