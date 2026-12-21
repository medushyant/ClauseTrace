import pytest
from conftest import pdf, post, sample

from app.compare import verify
from app.facts import amount, interval, parse_fact
from app.schemas import Finding, Source


def row(report, topic):
    return next(f for f in report["findings"] if f["topic"] == topic)


def test_payment_rule_and_replay(client):
    pair, text = sample()
    first = post(client, pair, text).json()
    second = post(
        client, pair, text.replace("30 calendar days after", "25 calendar days after")
    ).json()
    assert first["id"] != second["id"]
    assert [r["outcome"] for r in first["requests"]] == [
        "implemented",
        "partial",
        "not_implemented",
    ]
    assert second["summary"]["implemented"] == 2
    for r in (first, second):
        assert set(r["unexpected_topics"]) == {"confidentiality", "liability"}
        f = row(r, "payment")
        assert f["v2"][0]["section"] == "3" and f["v2"][0]["page"] == 2
        assert f["after"]["quantity"] == 25
        assert row(r, "assignment")["status"] == "absent"
    assert client.get("/api/comparisons/" + first["id"]).json() == first


@pytest.mark.parametrize(
    ("n", "unit", "event", "outcome", "extra"),
    [
        (23, "calendar", "receipt", "partial", []),
        (35, "calendar", "receipt", "not_implemented", ["quantity"]),
        (30, "calendar", "issue", "not_implemented", ["trigger"]),
        (30, "business", "receipt", "not_implemented", ["unit"]),
        (30, "calendar", "receipt", "implemented", []),
        (14, "calendar", "receipt", "not_implemented", []),
        (19, "business", "issue", "not_implemented", ["quantity", "unit", "trigger"]),
    ],
)
def test_payment_mutations(client, n, unit, event, outcome, extra):
    old = pdf(["7. Payments", "Invoices fall due 14 calendar days after receipt."])
    new = pdf(
        ["3. Logistics", "Meridian supports online services."],
        ["9.4 New timetable", f"The customer must pay in {n} {unit} days after {event}."],
    )
    data = post(client, [old, new], "Set invoice payment to 30 calendar days after receipt.").json()
    assert data["requests"][0]["outcome"] == outcome
    assert [x["field"] for x in data["unexpected_changes"]] == extra
    cite = row(data, "payment")["v2"][0]
    assert cite["page"] == 2 and cite["section"] == "9.4" and str(n) in cite["quote"]
    assert len(data["documents"][1]["unmatched"]) == 1


def test_change_names_and_order(client):
    old = pdf(
        [
            "1. Service terms",
            "Acorn provides hosting.",
            "2. Discontinuation",
            "Either party may terminate on 18 calendar days of written notice.",
        ]
    )
    new = pdf(
        [
            "1. A different heading",
            "Either party may terminate on 18 calendar days of written notice.",
            "2. Service terms",
            "Birch provides hosting.",
        ]
    )
    data = post(client, [old, new], "Set termination notice to eighteen calendar days.").json()
    f = row(data, "termination")
    assert f["status"] == "unchanged" and f["v2"][0]["section"] == "1"
    assert (
        data["requests"][0]["outcome"] == "implemented"
        and "Already" in data["requests"][0]["reason"]
    )


def test_conflicts_and_parties(client):
    data = post(client, *sample("C")).json()
    assert data["requests"][0]["outcome"] == "needs_review"
    assert [s["section"] for s in row(data, "termination")["v2"]] == ["1", "4"]
    doc = pdf(
        [
            "2. Cancellation",
            "Customer may terminate with 13 days notice.",
            "3. Termination",
            "Supplier may terminate with 43 days notice.",
        ]
    )
    f = row(post(client, [doc, doc]).json(), "termination")
    assert f["status"] == "needs_review" and "parties" in f["reason"]


def test_same_reverse_and_comparison_only(client):
    (a, b), text = sample("A")
    same = post(client, [a, a], text).json()
    assert not same["unexpected_changes"] and not same["summary"]["differences"]
    swapped = post(client, [b, a]).json()
    assert row(swapped, "assignment")["status"] == "removed"
    assert row(swapped, "renewal")["status"] == "added"
    assert not swapped["unexpected_topics"] and not swapped["requests"]


def test_trigger_day_and_grouping(client):
    data = post(client, *sample("E")).json()
    assert row(data, "liability")["status"] == "unchanged"
    assert {x["field"] for x in data["unexpected_changes"]} == {"unit", "trigger"}
    assert all(x["outcome"] == "not_implemented" for x in data["requests"])


def test_unclear_requests_and_conflicts(client):
    pair, _ = sample()
    text = "make this more favourable\n\nReduce payment to 25 calendar days\nSet payment to 26 calendar days\nDelete renewal and extend payment\nChange termination notice from 50 to 30 calendar days"
    r = post(client, pair, text).json()["requests"]
    assert [x["id"] for x in r] == list(range(1, 6))
    assert all(x["outcome"] == "needs_review" for x in r)


def test_negation_and_exception(client):
    docs = [
        pdf(["1. Transfer", f"The supplier may {why}assign this agreement{exception}."])
        for why, exception in [("", ""), ("not ", " except to affiliates")]
    ]
    f = row(post(client, docs).json(), "assignment")
    assert set(f["changed_fields"]) == {"rule", "exception"}
    assert f["after"]["rule"] == "prohibited"
    assert (
        parse_fact("assignment", "Neither party may assign without consent.").rule
        == "consent required"
    )
    assert parse_fact("renewal", "It renews automatically unless a party opts out.").opt_out
    assert parse_fact("renewal", "This does not renew automatically.").rule == "not automatic"
    assert parse_fact("termination", "A breach has a 20 day cure period.") is None


def test_continuation_and_unreliable_absence(client):
    old = pdf(["8. Billing", "Invoices are due within"], ["twenty-five calendar days of receipt."])
    new = pdf(["The supplier delivers software annually."])
    data = post(client, [old, new], "Delete invoice payment.").json()
    f = row(data, "payment")
    assert len(f["v1"]) == 2 and f["before"]["quantity"] == 25 and not f["v2"]
    assert f["status"] == "needs_review" and data["requests"][0]["outcome"] == "needs_review"
    assert data["warnings"] and data["documents"][1]["unmatched"][0]["section"] is None


def test_malformed_amount_and_currency():
    assert not amount("INR 4,00,00")
    assert amount("INR 1,00,000") == amount("INR 100,000") != (100000, "USD")
    assert amount("USD 1,020,501") == (1020501, "USD")
    assert interval("twenty four working days") == (24, "business day")
    assert interval("10 days") != (10, "calendar day")


def test_wrong_evidence_aborts():
    s = Source(id="unique", version="v1", page=1, section="2", heading="Payment", quote="Fees")
    sides = {"v1": [s], "v2": []}
    f = Finding(topic="payment", status="removed", reason="Check", **sides)
    with pytest.raises(ValueError):
        verify([f], {"payment": sides}, [s.model_copy(update={"quote": "Changed"})])


def test_digits_after_page_break_are_not_a_heading(client):
    doc = pdf(["4. Invoices", "Invoices are due within"], ["37 calendar days after receipt."])
    r = post(client, [doc, doc], "Set invoice payment to 37 calendar days after receipt.").json()
    assert r["requests"][0]["outcome"] == "implemented"
    assert [s["section"] for s in row(r, "payment")["v1"]] == ["4", "4"]


def test_unsupported_request_and_negation(client):
    data = post(
        client,
        sample()[0],
        "Do not delete the renewal clause.\nSet invoice payment to 25 calendar days after approval.",
    ).json()
    assert data["requests"][0]["outcome"] == "implemented"
    assert data["requests"][1]["outcome"] == "needs_review"


def test_substantive_unrecognized_payment_qualifier(client):
    docs = [
        pdf(["2. Fees", "The invoice is due within 23 calendar days after receipt" + suffix])
        for suffix in (".", " of an approved invoice.")
    ]
    assert row(post(client, docs).json(), "payment")["status"] == "needs_review"


def test_scope_and_changed_exception(client):
    old = pdf(["1. Assignment", "The supplier may not assign without prior written consent."])
    new = pdf(
        [
            "2. Transfer",
            "The supplier may not assign without prior written consent except to an affiliate.",
        ]
    )
    report = post(client, [old, new], "Require written consent for assignment.").json()
    assert report["requests"][0]["outcome"] == "implemented"
    assert [x["field"] for x in report["unexpected_changes"]] == ["exception"]


def test_wrong_units_on_request_only(client):
    pair, _ = sample()
    data = post(client, pair, "Set invoice payment to 25 business days after receipt.").json()
    assert data["requests"][0]["outcome"] == "not_implemented"


def test_unsupported_old_payment_and_explicit_bound(client):
    pair, _ = sample()
    for request in (
        "Pay within at most 27 calendar days after receipt.",
        "Set invoice payment from 10 to 25 calendar days",
        "Reduce termination notice to less than 32 days.",
    ):
        assert post(client, pair, request).json()["requests"][0]["outcome"] == "needs_review"
