"""Check actual outbound instructions and valid-shaped but untrustworthy selections."""

import json

import httpx
import pytest
from conftest import post, sample
from fastapi.testclient import TestClient
from test_gemini import CONSENT
from test_gemini import connected as connected

from app.main import create_app
from app.provider import Config
from app.rules import COMMON, RULES, VERSION, strictly_between
from app.schemas import Topic


def choose(data, topic):
    return {"topic": topic, "refs": data["options"][topic]["refs"]}


def test_policy_reaches_each_wire_request(tmp_path):
    recorded = []
    cfg = Config()
    cfg.google_key = "test-only"
    note = "Set payment to 30 calendar days after receipt."

    def send(req):
        wire = json.loads(req.content)
        prompt = wire["systemInstruction"]["parts"][0]["text"]
        data = json.loads(wire["contents"][0]["parts"][0]["text"])
        recorded.append((prompt, data))
        if "note" in data:
            output = {"edits": [note], "clarifications": []}
        elif "options" in data:
            output = {"selections": [choose(data, "payment")]}
        else:
            output = {"matches": [], "readings": []}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(output)}]}}
                ]
            },
        )

    with TestClient(create_app(tmp_path / "audit.db", cfg, httpx.MockTransport(send))) as c:
        assert c.post("/api/requests/parse", json=dict(text=note, allow_external=True)).is_success
        report = post(c, *sample("D"), **CONSENT).json()
        assert report["insights"][0]["topic"] == "payment"
        question = "Which payment terms changed in the second draft?"
        answer = c.post(
            f"/api/comparisons/{report['id']}/questions",
            json=dict(text=question, allow_external=True),
        ).json()
        assert answer["model"] and "25 calendar days" in answer["answer"]
    assert len(recorded) == 4
    assert set(RULES) == set(Topic)
    for prompt, data in recorded:
        assert COMMON in prompt and VERSION in prompt
        assert note not in prompt and question not in prompt
        for topic, rule in RULES.items():
            assert (rule in prompt) == (
                topic in data.get("options", ["payment"] if "note" in data else RULES)
            )
    assert set(recorded[1][1]) == {"passages"}
    assert "payment" in recorded[2][1]["options"]
    assert set(recorded[3][1]["options"]) == {"payment"}


@pytest.mark.parametrize(
    "change",
    [{}, {"draft": "v1"}, {"unit": "business day"}, {"quantity": 30}, {"trigger": "issue"}],
)
def test_reading_may_defer_but_cannot_overwrite(connected, change):
    c, _, replies = connected

    def discover(data):
        s = next(
            p for p in data["passages"] if p["draft"] == "v2" and "payment" in p["known_topics"]
        )
        reading = dict(
            draft="v2",
            ref=s["ref"],
            topic="payment",
            quantity=25,
            unit="calendar day",
            trigger="receipt",
        )
        return {"matches": [], "readings": [reading | change]}

    replies.extend([discover, lambda data: {"selections": [choose(data, "payment")]}])
    report = post(c, *sample(), **CONSENT).json()
    assert report["ai_readings"] == 1
    assert report["requests"][1]["observed"]["quantity"] == 25
    assert report["requests"][1]["outcome"] == ("needs_review" if change else "partial")
    assert ("Needs review" in report["insights"][0]["text"]) == bool(change)


@pytest.mark.parametrize(
    "problem",
    ["partial", "duplicate", "other", "mixed", "unknown", "wrong-topic", "missing-topic", "valid"],
)
def test_selection_integrity(connected, problem):
    c, _, replies = connected
    r = post(c, *sample()).json()

    def respond(data):
        payment = choose(data, "payment")
        notice = choose(data, "termination")
        a, b = payment["refs"]
        wrong = {
            "partial": [a],
            "duplicate": [a, a],
            "other": notice["refs"],
            "mixed": [a, notice["refs"][0]],
            "unknown": [a, "S999"],
        }
        selections = [dict(topic="payment", refs=wrong.get(problem, [a, b])), notice]
        if problem == "wrong-topic":
            selections[0]["topic"] = "renewal"
        if problem == "missing-topic":
            selections.pop()
        return {"selections": selections}

    replies.append(respond)
    result = c.post(
        f"/api/comparisons/{r['id']}/questions",
        json=dict(text="What changed in payment and termination?", allow_external=True),
    ).json()
    if problem == "valid":
        assert result["model"] and len(result["sources"]) == 4
        assert "25 calendar days" in result["answer"] and "90 calendar days" in result["answer"]
    else:
        assert not result["model"] and result["warning"]


def test_conflicting_evidence_never_completes_request(connected):
    c, _, replies = connected
    r = post(c, *sample("C")).json()
    replies.append(lambda data: {"selections": [choose(data, "termination")]})
    result = c.post(
        f"/api/comparisons/{r['id']}/questions",
        json=dict(text="What is the termination period?", allow_external=True),
    ).json()
    assert "Needs review" in result["answer"]
    assert len(result["sources"]) == 3
    assert all(n in result["answer"] for n in ("30", "45"))


def test_partial_is_strict_in_both_directions():
    for start, end in [(15, 30), (30, 15)]:
        assert strictly_between(start, 25, end)
        assert not any(strictly_between(start, x, end) for x in [10, 15, 30, 35])
