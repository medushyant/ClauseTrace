"""Validate independent readings and build server-owned explanations."""

import re

from .facts import describe, parse_fact, topics
from .rules import TIME


def disagreements(readings, refs, known):
    """Never let an external reading overwrite a local fact or create an approval."""
    conflicts = set()
    seen = set()
    for reading in readings:
        s = refs.get(reading.ref)
        topic = reading.topic
        key = (reading.ref, topic)
        if s is None or topic not in known[s.id] or topic not in TIME or key in seen:
            raise ValueError("Invalid independent reading")
        seen.add(key)
        fact = parse_fact(topic, s.quote, s.heading)
        if (
            not fact
            or reading.draft != s.version
            or (fact.quantity, fact.unit, fact.trigger)
            != (reading.quantity, reading.unit, reading.trigger)
        ):
            conflicts.add(topic)
    missing = {
        topic
        for ref, source in refs.items()
        for topic in known[source.id]
        if topic in TIME
        and (ref, topic) not in seen
        and parse_fact(topic, source.quote, source.heading)
    }
    return conflicts, sorted(missing)


def describe_side(fact):
    detail = describe(fact)
    qualifiers = [fact.party, fact.scope]
    if fact.written:
        qualifiers.append("written")
    if fact.opt_out:
        qualifiers.append("opt-out")
    if fact.exception:
        qualifiers.append("check exception in source")
    return ", ".join([detail] + [item for item in qualifiers if item])


def comparison(f):
    if f.status == "removed":
        return (
            "No matching revised passage was found. Check for rewording before relying on removal."
        )
    if f.before and f.after:
        a, b = describe_side(f.before), describe_side(f.after)
        if f.status == "unchanged":
            return f"Both drafts specify {a}."
        if a != b:
            return f"Original draft — {a}. Revised draft — {b}."
    return f.reason


def choices(findings, requests, refs):
    """Each selection binds one claim to an entire topic's evidence in this batch."""
    keys = {s.id: k for k, s in refs.items()}
    options = {}
    for f in findings:
        evidence = f.v1 + f.v2
        if not evidence or any(s.id not in keys for s in evidence):
            continue
        topic = f.topic.value
        rows = [r for r in requests if r.topic == topic]
        uncertain = f.status == "needs_review" or any(r.outcome == "needs_review" for r in rows)
        if uncertain:
            reason = (
                f.reason
                if f.status == "needs_review"
                else next(r.reason for r in rows if r.outcome == "needs_review")
            )
            text = "Needs review. " + reason
        else:
            text = comparison(f)
            if rows:
                text += " " + " ".join(
                    f"Edit {r.id} ({r.outcome.replace('_', ' ')}). {r.reason}" for r in rows[:2]
                )
                if len(rows) > 2:
                    text += " See the checklist for additional edits."
        options[topic] = dict(refs=[keys[s.id] for s in evidence], text=text)
    return options


def select(selection, options, refs):
    item = options.get(selection.topic)
    if (
        not item
        or len(selection.refs) != len(item["refs"])
        or set(selection.refs) != set(item["refs"])
    ):
        raise ValueError("Incomplete or unrelated evidence")
    return item["text"], [refs[k] for k in item["refs"]]


def relevant(question, selected):
    asked = set(topics(question))
    if asked and asked != set(selected):
        return False
    return not re.search(
        r"\b(?:bank|account number|routing|iban|swift|payment method|method of payment|signing advice|should I sign)\b",
        question,
        re.I,
    )
