"""Grounding regressions using isolated reports and simulated Gemini responses."""

import pytest
from conftest import pdf, post, sample
from test_gemini import CONSENT
from test_gemini import connected as connected

PAY = "What changed in payment?"
GOOD = "Original draft — 15 calendar days after receipt. Revised draft — 25 calendar days after receipt."
REVERSED = "Payment moved from 25 calendar days to 15 calendar days after receipt."
NOTE = "Set invoice payment to 30 calendar days after receipt."


def compare(client, *args, **kwargs):
    response = post(client, *args, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


def ask(connected, key, question, text, *, abstain=False, select_topic=None):
    c, calls, replies = connected
    r = compare(c, *sample(key))
    path = "/api/comparisons/" + r["id"]

    def respond(data):
        # All IDs are genuine, supplied by this request. Test meaning, not ID guessing.
        refs = [s["ref"] for s in data["passages"]]
        assert 0 < len(refs) <= 12
        if abstain:
            return {"selections": []}
        if select_topic:
            return {"selections": [{"topic": select_topic, "refs": refs}]}
        # A provider returning arbitrary prose alongside genuine references must fail closed.
        return {"selections": [{"topic": list(data["options"])[0], "refs": refs, "answer": text}]}

    replies.append(respond)
    response = c.post(path + "/questions", json={"text": question, "allow_external": True})
    assert response.status_code == 200 and len(calls) == 1 and not replies
    assert c.get(path).json() == r, "Q&A must not alter the saved comparison"
    return response.json()


@pytest.mark.parametrize(
    "key,question,text",
    [
        pytest.param("D", PAY, GOOD, id="correct-direction"),
        pytest.param(
            "D",
            "Was my payment request met?",
            "5 calendar days short of the requested 30",
            id="correct-outcome",
        ),
        pytest.param(
            "B",
            "Does the revised draft renew automatically?",
            "Revised draft — written agreement",
            id="correct-renewal",
        ),
    ],
)
def test_supported_answer(connected, key, question, text):
    reply = ask(connected, key, question, text, select_topic="renewal" if key == "B" else "payment")
    assert text in reply["answer"] and reply["model"]
    assert {s["version"] for s in reply["sources"]} == {"v1", "v2"}


@pytest.mark.parametrize(
    "key,question,text",
    [
        pytest.param(
            "D", PAY, "The revised deadline is 999 calendar days.", id="fabricated-number"
        ),
        pytest.param("D", PAY, "The revised payment term is 25 business days.", id="wrong-unit"),
        pytest.param(
            "D", PAY, "The revised deadline is 25 calendar days after issue.", id="wrong-trigger"
        ),
        pytest.param(
            "D",
            PAY,
            "The revised deadline is 15 calendar days after receipt.",
            id="explicit-wrong-side",
        ),
        pytest.param("D", PAY, REVERSED, id="reversed-change"),
        pytest.param(
            "D",
            "When are invoices due in the revised draft?",
            "Invoices are due by day 30 after receipt.",
            id="target-as-observation",
        ),
        pytest.param(
            "D",
            "What payment method is required?",
            "Payment must be made by bank transfer.",
            id="invented-method",
        ),
        pytest.param(
            "D",
            "When are invoices due in the revised draft?",
            "Invoices are due within 15 calendar days after receipt.",
            id="implicit-wrong-side",
        ),
        pytest.param(
            "D",
            PAY,
            "The revised draft does not require payment within 25 calendar days after receipt.",
            id="negated-obligation",
        ),
        pytest.param(
            "D",
            PAY,
            "The supplier must pay within 25 calendar days after receipt.",
            id="invented-payer",
        ),
        pytest.param(
            "D",
            "Did we get the payment terms we requested?",
            "The payment request was granted in full.",
            id="false-success",
        ),
        pytest.param(
            "D",
            "What changed in termination and payment?",
            "Termination requires 25 calendar days of written notice and invoices are due in 30 calendar days after receipt.",
            id="cross-topic-swap",
        ),
        pytest.param(
            "D",
            "What is the revised liability cap?",
            "The revised cap is INR 2,000,000 per claim.",
            id="aggregate-to-per-claim",
        ),
        pytest.param(
            "B",
            "Does the revised draft renew automatically?",
            "The revised draft renews automatically without written consent.",
            id="renewal-polarity",
        ),
        pytest.param(
            "F",
            "Was renewal removed?",
            "Needs review. The renewal clause was removed.",
            id="token-hedge",
        ),
        pytest.param(
            "C",
            "What is the termination notice period?",
            "The notice period is 45 calendar days.",
            id="conflict-ignored",
        ),
        pytest.param(
            "C",
            "What is the termination notice period?",
            "Needs review. Only 45 calendar days of notice apply.",
            id="conflict-with-hedge",
        ),
    ],
)
def test_reject_false_answer(connected, key, question, text):
    reply = ask(connected, key, question, text)
    assert text not in reply["answer"], f"Displayed unsupported text: {reply['answer']}"
    assert not reply["model"], "Use a local finding or local evidence when rejecting model text"
    assert reply["sources"] or reply["warning"], "Offer evidence or explain abstention"
    if key == "C":
        assert len([s for s in reply["sources"] if s["version"] == "v2"]) == 2


def test_no_evidence_no_call(connected):
    c, calls, _ = connected
    r = compare(c, *sample("D"))
    reply = c.post(
        "/api/comparisons/" + r["id"] + "/questions",
        json={"text": "Who won Wimbledon?", "allow_external": True},
    ).json()
    assert not calls and not reply["model"] and not reply["sources"]


def test_explicit_abstention(connected):
    reply = ask(connected, "D", "What is the payment bank account?", "", abstain=True)
    assert not reply["sources"] and "verify" in reply["answer"]


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(REVERSED, id="reversed-change"),
        pytest.param("The payment request was granted in full.", id="false-success"),
        pytest.param("The revised payment term is 25 business days.", id="wrong-unit"),
    ],
)
def test_summary_filter_preserves_other_topics(connected, bad):
    c, calls, replies = connected

    def summary(data):
        opts = data["options"]
        return {
            "selections": [
                {"topic": bad, "refs": opts["payment"]["refs"]},
                {"topic": "confidentiality", "refs": opts["confidentiality"]["refs"]},
            ]
        }

    replies.extend([{"matches": []}, summary])
    r = compare(c, *sample("D"), **CONSENT)
    assert len(calls) == 2 and r["requests"][1]["outcome"] == "partial"
    assert any(b["topic"] == "confidentiality" for b in r["insights"])
    saved = c.get("/api/comparisons/" + r["id"]).json()
    assert saved["insights"] == r["insights"]
    assert all(bad not in b["text"] for b in saved["insights"]), f"Saved unsupported summary: {bad}"


@pytest.mark.parametrize(
    "note,edits,expected",
    [
        pytest.param(NOTE, [NOTE], 200, id="preserved-note"),
        pytest.param(NOTE, [NOTE.replace("calendar", "business")], 502, id="changed-day-type"),
        pytest.param(NOTE, [NOTE, "Allow unrestricted assignment."], 502, id="added-topic"),
        pytest.param(
            "Set payment to 30 days only if the goods arrive.",
            ["Set payment to 30 days."],
            502,
            id="lost-condition",
        ),
    ],
)
def test_checklist(connected, note, edits, expected):
    c, calls, replies = connected
    replies.append({"edits": edits, "clarifications": []})
    response = c.post("/api/requests/parse", json={"text": note, "allow_external": True})
    assert len(calls) == 1 and not c.get("/api/comparisons").json()
    assert response.status_code == expected, response.json()
    if expected == 200:
        assert response.json()["edits"] == edits


@pytest.mark.parametrize("mode", ["local", "miss", "found"])
def test_rewording_is_not_proof_of_deletion(connected, mode):
    c, calls, replies = connected
    phrase = "silence binds both parties for the next twelve months"
    original = pdf(["1. Renewal", "The contract renews automatically for 12 months."])
    revised = pdf(["1. Duration", "Upon expiry, " + phrase + "."])

    def discover(data):
        row = next(p for p in data["passages"] if p["draft"] == "v2")
        assert phrase in row["quote"]
        match = dict(topic="renewal", ref=row["ref"], phrase=phrase, interpretation="continuation")
        return {"matches": [match] if mode == "found" else []}

    if mode != "local":
        replies.extend([discover, {"selections": []}])
    r = compare(
        c,
        [original, revised],
        "Delete the entire renewal clause.",
        **({} if mode == "local" else CONSENT),
    )
    assert len(calls) == (0 if mode == "local" else 2)
    assert r["requests"][0]["outcome"] == "needs_review", r["requests"][0]["reason"]
