"""Exercise the real HTTP boundary with synthetic responses and temporary reports."""

import json

import httpx
import pytest
from conftest import pdf, post, sample
from fastapi.testclient import TestClient

from app.gemini import HOST
from app.main import create_app
from app.provider import Config

CONSENT = {"mode": "gemini", "allow_external": "true"}


@pytest.fixture
def connected(tmp_path):
    config = Config()
    config.google_key = "dummy-test-secret"
    calls = []
    replies = []

    def respond(req):
        assert str(req.url) == HOST + config.google_model + ":generateContent"
        assert req.headers["x-goog-api-key"] == config.google_key
        assert config.google_key.encode() not in req.content
        body = json.loads(req.content)
        assert "tools" not in body and body["generationConfig"]["responseJsonSchema"]
        data = json.loads(body["contents"][0]["parts"][0]["text"])
        calls.append(data)
        reply = replies.pop(0)
        if callable(reply):
            reply = reply(data)
        if isinstance(reply, httpx.Response):
            return reply
        if isinstance(reply, Exception):
            raise reply
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(
            200,
            json={
                "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
                "usageMetadata": {"totalTokenCount": 37},
            },
        )

    with TestClient(
        create_app(tmp_path / "gemini.db", config, httpx.MockTransport(respond))
    ) as client:
        yield client, calls, replies


def test_consent_required_per_action(connected):
    c, calls, _ = connected
    health = c.get("/api/health")
    assert health.json()["gemini"] and "dummy-test-secret" not in health.text
    assert post(c, *sample(), mode="gemini").status_code == 409
    assert c.post("/api/requests/parse", json={"text": "Delete renewal."}).status_code == 409
    assert (
        c.post(
            "/api/requests/parse", json={"text": "Delete renewal.", "allow_external": "true"}
        ).status_code
        == 422
    )
    r = post(c, *sample(), allow_external="true").json()
    assert r["mode_used"] == "local"
    q = c.post(
        "/api/comparisons/" + r["id"] + "/questions", json={"text": "What about liability?"}
    ).json()
    assert q["model"] is None and len(q["sources"]) == 2
    assert not calls


def test_missing_configuration(client):
    assert not client.get("/api/health").json()["gemini"]
    assert post(client, *sample(), **CONSENT).status_code == 409
    assert (
        client.post(
            "/api/requests/parse", json={"text": "Set 45 days", "allow_external": True}
        ).status_code
        == 409
    )
    assert post(client, *sample(), mode="semantic").status_code == 409


def test_semantic_discovery_is_review_only_and_reload_is_offline(connected):
    c, calls, replies = connected
    original = pdf(["1. Renewal", "The contract renews automatically for 12 months."])
    quote = "Inaction commits both sides to a further year."
    revised = pdf(["1. Services", "Help is available."], ["8.4 Duration", quote])

    def discover(d):
        s = next(s for s in d["passages"] if s["quote"] == quote)
        assert "renewal" not in s["known_topics"]
        return {
            "matches": [
                dict(
                    ref=s["ref"],
                    topic="renewal",
                    phrase="further year",
                    interpretation="continuation",
                )
            ]
        }

    def summarize(d):
        assert d["comparison"]["renewal"]["status"] == "needs_review"
        return {
            "bullets": [
                dict(
                    topic="renewal",
                    text="Possible continuation. Needs review.",
                    refs=[s["ref"] for s in d["passages"]],
                )
            ]
        }

    replies.extend([discover, summarize])
    response = post(
        c, [original, revised], "Delete the entire renewal clause.\nprivate test note", **CONSENT
    )
    report = response.json()
    assert report["mode_used"] == "gemini" and report["tokens"] == 74
    assert report["requests"][0]["outcome"] == "needs_review"
    f = next(f for f in report["findings"] if f["topic"] == "renewal")
    assert (
        f["v2"][0]["page"] == 2 and f["v2"][0]["section"] == "8.4" and f["v2"][0]["quote"] == quote
    )
    assert f["candidate_ids"] == [f["v2"][0]["id"]]
    assert len(report["insights"][0]["source_ids"]) == 2 and f["source_matched"]
    assert all(s not in str(calls) for s in ["private test note", "New Vendor.pdf", report["id"]])
    assert "dummy-test-secret" not in response.text
    assert c.get("/api/comparisons/" + report["id"]).json() == report
    assert len(calls) == 2


@pytest.mark.parametrize(
    "bad",
    [
        httpx.ReadTimeout("mock"),
        httpx.Response(429),
        httpx.Response(403),
        httpx.Response(307, headers={"Location": "https://outside.example"}),
        httpx.Response(200, content=b"x" * 100000),
        httpx.Response(200, json={"candidates": []}),
        "[",
        {
            "matches": [
                dict(topic="renewal", ref="S999", phrase="unknown", interpretation="continuation")
            ]
        },
        {"matches": [dict(topic="renewal", ref="S1", phrase="invented", interpretation="expiry")]},
        {"matches": [], "extra": "invalid"},
    ],
)
def test_invalid_gemini_does_not_approve_deletion(connected, bad):
    c, calls, replies = connected
    replies.append(bad)
    report = post(c, *sample("A"), **CONSENT).json()
    assert len(calls) == 1 and report["mode_used"] == "local" and report["warnings"]
    assert report["requests"][1]["outcome"] == "needs_review"
    assert report["unexpected_topics"] == ["assignment"]
    assert report["insights"] == []


def test_invalid_summary_preserves_comparison(connected):
    c, _, replies = connected
    replies.extend(
        [
            {"matches": []},
            {
                "bullets": [
                    dict(topic="payment", refs=["S1"], text="Invoices are due in 9999 days.")
                ]
            },
        ]
    )
    r = post(c, *sample(), **CONSENT).json()
    assert r["model"] and r["warnings"] and not r["insights"]
    assert r["requests"][1]["outcome"] == "partial"


def test_draft_and_validation(connected):
    c, calls, replies = connected
    edits = ["Delete the renewal clause.", "Set payment to 30 days."]
    replies.extend(
        [
            dict(edits=edits, clarifications=["Business or calendar days?"]),
            dict(edits=["Pay in 50 days."], clarifications=[]),
        ]
    )
    data = {"text": "Remove renewal and set payment to 30 days.", "allow_external": True}
    assert c.post("/api/requests/parse", json=data).json()["edits"] == edits
    assert calls == [{"note": data["text"]}]
    assert c.post("/api/requests/parse", json=data).status_code == 502
    assert c.get("/api/comparisons").json() == []


def test_question_scoped_to_saved_evidence(connected):
    c, calls, replies = connected
    report = post(c, *sample()).json()
    path = "/api/comparisons/" + report["id"]
    c.post(
        path + "/reviews",
        json=dict(target_kind="request", target_id=2, decision="confirmed", note="Private memo"),
    )
    replies.extend(
        [
            {"answer": "Payment moved from 15 to 25 calendar days.", "refs": ["S1", "S2"]},
            {"answer": "Pay in 999 days.", "refs": ["S1"]},
            {"answer": "Wrong id", "refs": ["other-report"]},
            {"answer": "", "refs": []},
        ]
    )

    def ask():
        return c.post(
            path + "/questions", json=dict(text="What changed in payment?", allow_external=True)
        ).json()

    r = ask()
    assert r["model"] and len(r["sources"]) == 2
    assert all(s["id"].startswith(report["id"]) for s in r["sources"])
    assert all("Private memo" not in str(d) for d in calls)
    for _ in range(2):
        fallback = ask()
        assert fallback["warning"] and not fallback["model"] and fallback["sources"]
    assert not ask()["sources"]
    assert c.get(path).json()["findings"] == report["findings"]
    assert c.delete(path).status_code == 204
    assert (
        c.post(path + "/questions", json=dict(text="Payment?", allow_external=True)).status_code
        == 404
    )
    assert len(calls) == 4


def test_question_cannot_suppress_conflict(connected):
    c, _, replies = connected
    r = post(c, *sample("C")).json()
    replies.append({"answer": "The notice period is 45 calendar days.", "refs": ["S1"]})
    q = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json=dict(text="What is the termination period?", allow_external=True),
    ).json()
    assert q["warning"] and not q["model"] and "review" in q["answer"]
    assert len([s for s in q["sources"] if s["version"] == "v2"]) == 2


def test_openai_fallback_keeps_extra_fields(tmp_path):
    # The legacy adapter also requires its own explicit credential.
    cfg = Config()
    cfg.key = "dummy"
    cfg.model = "test"

    def fail(_):
        raise httpx.ReadTimeout("timeout")

    with TestClient(create_app(tmp_path / "test.db", cfg, httpx.MockTransport(fail))) as client:
        r = post(client, *sample(), mode="assisted", allow_external="true").json()
    assert (
        r["unexpected_topics"] == ["confidentiality", "liability"]
        and r["summary"]["needs_review"] == 2
    )


@pytest.mark.parametrize(
    "note,edit",
    [
        ("Pay in 30 days.", "Pay in 30 business days."),
        ("Pay within 30 days after receipt.", "Pay within 30 days after issue."),
        ("Pay in 20 working days.", "Pay in 20 calendar days."),
        ("Set the cap at INR 500,000.", "Set the cap at USD 500,000."),
        ("Do not remove renewal.", "Remove renewal."),
        ("Disable automatic renewal.", "Delete the renewal clause."),
    ],
)
def test_checklist_cannot_silently_change_constraints(connected, note, edit):
    c, _, replies = connected
    replies.append(dict(edits=[edit], clarifications=[]))
    response = c.post("/api/requests/parse", json={"text": note, "allow_external": True})
    assert response.status_code == 502
    assert c.get("/api/comparisons").json() == []


def test_v1_report_defaults(client):
    from app.schemas import Report

    report = post(client, *sample()).json()
    for key in ("insights", "semantic", "ai_passages", "discoveries"):
        del report[key]
    for finding in report["findings"]:
        del finding["candidate_ids"]
    report["pipeline_version"] = "1.0.0"
    loaded = Report.model_validate(report)
    assert not loaded.insights and not loaded.semantic
    assert loaded.requests[1].outcome == "partial"


def test_summary_retains_independent_verified_bullets(connected):
    c, _, replies = connected

    def digest(data):
        def cite(topic):
            return [s["ref"] for s in data["passages"] if topic in s["topics"]]

        return {
            "bullets": [
                dict(topic="renewal", text="Renewal is definitely removed.", refs=cite("renewal")),
                dict(
                    topic="payment",
                    text="Payment went from 15 calendar days in v1 to 30 calendar days in v2.",
                    refs=cite("payment"),
                ),
            ]
        }

    replies.extend([{"matches": []}, digest])
    r = post(c, *sample("F"), **CONSENT).json()
    assert len(r["insights"]) == 1
    assert (
        r["insights"][0]["text"]
        == "Payment went from 15 calendar days in the original draft to 30 calendar days in the revised draft."
    )
    assert "renewal" in r["warnings"][0]


@pytest.mark.parametrize(
    "answer",
    [
        "Payment moved to 25 business days.",
        "Payment is due within thirty calendar days.",
        "Payment is due within 25 months.",
    ],
)
def test_reject_changed_units_or_word_numbers(connected, answer):
    c, _, replies = connected
    r = post(c, *sample()).json()
    replies.append(dict(answer=answer, refs=["S1", "S2"]))
    data = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json=dict(text="What is the payment deadline?", allow_external=True),
    ).json()
    assert data["sources"] and not data["model"] and data["warning"]


def test_reject_currency_substitution(connected):
    c, _, replies = connected
    r = post(c, *sample("F")).json()
    replies.append(dict(answer="The cap was USD 500,000.", refs=["S1", "S2"]))
    data = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json=dict(text="What changed in liability?", allow_external=True),
    ).json()
    assert data["sources"] and not data["model"] and data["warning"]


@pytest.mark.parametrize(
    "note,edits",
    [
        (
            "Pay in 30 days and set termination notice to 45 days.",
            ["Set payment to 45 days.", "Set termination notice to 30 days."],
        ),
        ("Delete the renewal clause and pay in 30 days.", ["Set payment to 30 days."]),
        ("Delete the renewal clause.", ["Keep the renewal clause."]),
        ("Require supplier payment in 30 days.", ["Require customer payment in 30 days."]),
        (
            "Pay in 30 days and require written consent for assignment.",
            ["Set payment to 30 days.", "Require consent for assignment."],
        ),
    ],
)
def test_checklist_preserves_topics_and_assignments(connected, note, edits):
    c, _, replies = connected
    replies.append(dict(edits=edits, clarifications=[]))
    r = c.post("/api/requests/parse", json={"text": note, "allow_external": True})
    assert r.status_code == 502


def test_unrelated_question_sends_no_excerpts(connected):
    c, calls, replies = connected
    r = post(c, *sample()).json()
    replies.append({"answer": "", "refs": []})
    q = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json={"text": "What is the weather?", "allow_external": True},
    ).json()
    assert not calls and not q["sources"] and not q["model"]


def test_one_sided_answer_links_both_payment_drafts(connected):
    c, _, replies = connected
    r = post(c, *sample()).json()
    replies.append({"answer": "Payment changed from 15 to 25 calendar days.", "refs": ["S1"]})
    q = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json={"text": "What changed in payment?", "allow_external": True},
    ).json()
    assert {s["version"] for s in q["sources"]} == {"v1", "v2"}


@pytest.mark.parametrize(
    "answer",
    [
        "The revised payment deadline is 15 calendar days after receipt.",
        "The payment deadline is 25 calendar days after issue.",
        "The payment request was fully implemented.",
    ],
)
def test_reject_wrong_draft_trigger_and_outcome(connected, answer):
    c, _, replies = connected
    r = post(c, *sample()).json()
    replies.append({"answer": answer, "refs": ["S1", "S2"]})
    result = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json={"text": "What changed in payment?", "allow_external": True},
    ).json()
    assert result["sources"] and result["warning"] and not result["model"]


def test_failed_discovery_with_missing_topic_does_not_approve_delete(connected):
    c, _, replies = connected
    replies.append(httpx.Response(429))
    pair = [pdf(["1. Services", "Support is available by telephone."])] * 2
    r = post(c, pair, "Delete the entire assignment clause.", **CONSENT).json()
    assert r["requests"][0]["outcome"] == "needs_review"


def test_overview_keeps_real_changes_and_uncertainty(connected):
    c, calls, _ = connected
    report = post(c, *sample("F")).json()
    path = "/api/comparisons/" + report["id"] + "/questions"
    overview = c.post(path, json={"text": "What are the key changes?"}).json()
    expected = {
        s["id"]
        for f in report["findings"]
        if f["topic"] in {"renewal", "liability", "payment"}
        for s in f["v1"] + f["v2"]
    }
    assert len(expected) == 6 and {s["id"] for s in overview["sources"]} == expected
    extra = c.post(path, json={"text": "What changed without my asking?"}).json()
    assert [s["heading"] for s in extra["sources"]] == ["Liability", "Liability"]
    assert not calls


def test_no_unrequested_change_never_sends_full_draft(connected):
    c, calls, _ = connected
    original = sample()[0][0]
    r = post(c, [original, original], "Keep the payment clause.").json()
    result = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json={"text": "What changed without my asking?", "allow_external": True},
    ).json()
    assert result["warning"] and not result["sources"] and not calls


def test_reorder_allowed_but_not_swapping_targets_across_lines(connected):
    c, _, replies = connected
    lines = ["Pay in 30 days.", "Set termination notice to 45 days."]
    replies.extend(
        [
            dict(edits=lines[::-1], clarifications=[]),
            dict(
                edits=["Pay in 45 days.", "Set termination notice to 30 days."], clarifications=[]
            ),
        ]
    )
    note = {"text": "\n".join(lines), "allow_external": True}
    assert c.post("/api/requests/parse", json=note).status_code == 200
    assert c.post("/api/requests/parse", json=note).status_code == 502
