"""Beyond the five regression pairs: preserve polarity, scope and provenance."""

import pytest
from conftest import pdf, post, sample

from app import retrieval
from app.facts import parse_fact
from app.provider import Config
from app.schemas import Source

DELETE = "Delete the entire renewal clause."
ORIGINAL = "The agreement renews automatically for twelve months unless either party opts out."


@pytest.mark.parametrize(
    "heading,body",
    [
        ("Duration", "The contract continues for another year unless the buyer objects."),
        ("Fees", "The agreement remains in force for successive annual periods. Fees stay fixed."),
        (
            "Operations",
            "Both parties remain bound for successive one-year terms unless either gives notice.",
        ),
        ("Term", "On every anniversary, a fresh year begins by default unless one side objects."),
    ],
)
def test_moved_continuation(client, heading, body):
    old = pdf(["2. Renewal", ORIGINAL])
    new = pdf(["1. Help desk", "Contact us by phone."], ["9. " + heading, body])
    r = post(client, [old, new], DELETE).json()
    f = next(x for x in r["findings"] if x["topic"] == "renewal")
    assert r["requests"][0]["outcome"] == f["status"] == "needs_review"
    assert f["v2"][0]["quote"] == body and f["v2"][0]["page"] == 2 and f["v2"][0]["section"] == "9"
    assert f["v2"][0]["id"] in f["candidate_ids"]
    assert r["documents"][1]["candidates"] == 1


@pytest.mark.parametrize(
    "text",
    [
        "The help desk is available by email.",
        "Insurance coverage continues for another year unless either party objects.",
        "Backup records remain in force for another year.",
        "The supplier must retain archived records for twelve months after the agreement ends.",
    ],
)
def test_real_deletion_with_unrelated_text(client, text):
    r = post(client, [pdf(["1. Renewal", ORIGINAL]), pdf(["2. Other", text])], DELETE).json()
    assert r["requests"][0]["outcome"] == "implemented" and not r["discoveries"]


def test_replacement_versus_removal(client):
    pair = [pdf(["1. Renewal", s]) for s in [ORIGINAL, "Automatic renewal is not permitted."]]
    for instruction, expected in [
        ("Require automatic renewal.", "not_implemented"),
        (DELETE, "not_implemented"),
        ("Disable automatic renewal.", "implemented"),
    ]:
        assert post(client, pair, instruction).json()["requests"][0]["outcome"] == expected


def test_unresolved_conditions_and_insurance():
    assert (
        parse_fact("renewal", "Renewal is automatic only if both parties consent in writing.")
        is None
    )
    assert (
        parse_fact("renewal", "The insurance policy renews automatically every twelve months.")
        is None
    )
    assert parse_fact("assignment", "The supplier may not assign with or without consent.") is None


def test_aggregate_cap_must_match_scope(client):
    pair = [
        pdf(["1. Liability", "The aggregate liability cap is INR 100,000."]),
        pdf(["1. Liability", "Liability is capped at INR 500,000 per claim."]),
    ]
    r = post(client, pair, "Set the aggregate liability cap to INR 500,000.").json()
    assert r["requests"][0]["outcome"] == "not_implemented"
    assert "scope" in r["requests"][0]["reason"] and r["unexpected_changes"][0]["field"] == "scope"


def test_cedar_is_an_input_only(client):
    assert client.get("/api/examples?extended=true").json()[-1]["name"] == "Cedar"
    data = post(client, *sample("F")).json()
    assert [row["outcome"] for row in data["requests"]] == ["needs_review", "implemented"]
    assert data["unexpected_topics"] == ["liability"]


def test_semantic_only_match_and_negative(monkeypatch):
    sources = [
        Source(id=str(i), page=1, section="1", version="v2", heading="Dates", quote=quote)
        for i, quote in enumerate(
            [
                "A fresh twelve-month term takes effect at expiry.",
                "Either party may end the agreement without cause on 30 days of notice.",
                "The insurance policy covers the agreement for twelve months.",
            ]
        )
    ]
    monkeypatch.setattr(retrieval, "rank", lambda *_: {s.id: 0.81 for s in sources})
    discovered, _ = retrieval.expand({"renewal": {"v1": [], "v2": []}}, sources, Config(), True, [])
    assert [(d.method, d.source_id) for d in discovered] == [("minilm", "0")]


def test_silence_and_extra_period(client):
    pair = [
        pdf(["1. Renewal", ORIGINAL]),
        pdf(["4. Duration", "Silence commits both sides to a further year."]),
    ]
    data = post(client, pair, DELETE).json()
    assert data["requests"][0]["outcome"] == "needs_review"
    assert data["discoveries"][0]["method"] == "phrase"


def test_written_notice_is_not_written_agreement():
    assert (
        parse_fact(
            "renewal", "The agreement renews for one year unless a party gives written notice."
        )
        is None
    )


def test_conditional_automatic_requires_review():
    assert (
        parse_fact(
            "renewal", "This agreement renews automatically if both parties sign a new order."
        )
        is None
    )


def test_fixed_term_and_opt_out_do_not_swap():
    # Both clauses mention a duration, but only the permission to exit changed.
    assert (
        parse_fact(
            "renewal", "Automatic renewal applies for twelve months with no opt-out."
        ).opt_out
        is False
    )
