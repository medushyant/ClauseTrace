"""Parse one instruction at a time, then cross-check the list before judging."""

import re

from .facts import (
    INTERVAL,
    actor,
    amount,
    describe,
    interval,
    normalize,
    parse_fact,
    topics,
    trigger,
)
from .rules import strictly_between
from .schemas import Fact, RequestResult


def parse_line(i, line, findings):
    text = normalize(line)
    choices = topics(text)
    if not choices and re.search(r"\bnotice\b", text):
        choices = ["termination"]
    row = RequestResult(id=i, topic=choices[0] if len(choices) == 1 else "unknown", text=line)
    if row.topic == "unknown":
        return row
    t = row.topic
    f = findings[t]
    row.observed = f.after
    if re.fullmatch(
        r"(?:do not|don't|never) (?:remove|delete|drop) (?:the )?(?:entire )?\w+(?: clause| provision)?[.]?",
        text,
    ):
        row.operation = "preserve"
        return row
    if re.search(
        r"\b(at least|at most|up to|under|over|minimum|maximum|more than|less than|no later|no fewer|if|unless|except|excluding|before|or|don't|do not (?!change\b|renew\b)|do not change .+ to|breach|cure|approval|approved|earlier|later|only|valid invoice|undisputed|but|never)\b",
        text,
    ):
        row.reason = "Split alternatives or conditions into separate exact targets."
        return row
    if re.search(r"\b(keep|retain|preserve|leave|do not change)\b", text) and not re.search(
        r"\d", text
    ):
        row.operation = "preserve"
        return row
    if re.search(r"\bnot (?:delete|remove|drop|eliminate)\b", text):
        return row
    if re.search(r"\b(delete|remove|drop|eliminate)\b", text) and not re.search(
        r"automatic|auto[- ]?renew|opt[- ]?out|consent|cap|days?|years?|months?|except|written| and ",
        text,
    ):
        row.operation = "delete"
        return row
    target = Fact(party=actor(text))
    if t == "payment" and target.party == "customer":
        target.party = None
    if t == "renewal" and re.search(
        r"disable|stop|remove automatic|no automatic|not renew|eliminate automatic|prohibit automatic|automatic renewal (?:is )?not (?:permitted|allowed)",
        text,
    ):
        row.operation = "disable"
        target.rule = (
            "written agreement" if re.search("written|in writing", text) else "not automatic"
        )
    elif t == "assignment":
        target = parse_fact(t, text)
        if not target:
            return row
    elif t == "liability":
        if re.search(r"per claim|each claim", text):
            target.scope = "per claim"
        elif re.search(r"aggregate|total", text):
            target.scope = "aggregate"
        if amount(text):
            target.quantity, target.currency = amount(text)
            target.rule = "capped"
        elif "unlimited" in text or "uncapped" in text:
            target.rule = "unlimited"
        else:
            return row
    else:
        if re.search(r"\b(?:not|delete|remove|by|and)\b", text):
            return row
        change = re.search(r"\bfrom (.+?) to (.+)", text)
        if change:
            old = change[1]
            pair = interval(old)
            old_value = pair[0] if pair else int(old) if re.fullmatch(r"\d{1,7}", old) else None
            if (
                not f.before
                or old_value != f.before.quantity
                or (pair and pair[1] != f.before.unit)
                or (t == "payment" and trigger(old) and trigger(old) != f.before.trigger)
            ):
                row.reason = "The stated starting value does not match the original clause."
                return row
            text = change[2]
        duration = interval(text)
        if not duration or len(re.findall(r"\d+", text)) != 1:
            if t != "renewal" or "automatic" not in text or INTERVAL.search(text):
                return row
        else:
            target.quantity, target.unit = duration
        if t == "termination":
            if "written" in text:
                target.written = True
            if "without cause" in text or "convenience" in text:
                target.scope = "without cause"
        if t in ("payment", "confidentiality"):
            target.trigger = trigger(text)
            if not target.trigger and re.search("after|from|recei|issu|deliver", text):
                return row
        if t == "renewal" and "automatic" in text:
            target.rule = "automatic"
    row.target = target
    if row.operation != "disable":
        row.operation = "add" if re.search(r"\b(add|insert|introduce)\b", text) else "set"
    return row


def compatible(a, b):
    if a.operation in ("preserve", "delete") or b.operation in ("preserve", "delete"):
        return a.operation == b.operation
    return all(getattr(b.target, k) in (None, value) for k, value in a.target.fields().items())


def judge(r, f):
    a, b = f.before, f.after
    if f.status == "needs_review":
        return "needs_review", f.reason
    if r.operation == "delete":
        if b:
            return (
                "not_implemented",
                f"The clause is still present in the revised draft ({describe(b)}).",
            )
        return "implemented", "All pages checked. " + (
            "No matching clause was found in the revision."
            if a
            else "No matching clause was found in either draft."
        ) + " Verify possible rewording before relying on this result."
    if r.operation == "preserve":
        return (
            ("implemented", "The supported terms are unchanged.")
            if f.status == "unchanged"
            else ("needs_review", "No clause to preserve.")
            if f.status == "absent"
            else ("not_implemented", f.reason)
        )
    if not b:
        return "needs_review", "No revised passage supports this target. Verify the missing term."
    wanted = r.target

    def meets(fact):
        if not fact:
            return False
        return all(
            getattr(fact, k) == v
            or (k == "rule" and v == "not automatic" and fact.rule == "written agreement")
            for k, v in wanted.fields().items()
        )

    if meets(b):
        return "implemented", (
            "Already present in the original. " if meets(a) else ""
        ) + f"The revised draft specifies {describe(b)}, matching the request."
    if any(getattr(b, k) is None for k in wanted.fields()) and b.rule != "unlimited":
        return (
            "needs_review",
            "The draft does not specify every requested qualifier. Verify the scope and units.",
        )
    q = wanted.quantity
    if q is not None and a and a.quantity is not None and b.quantity is not None:
        same = all(getattr(a, k) == getattr(b, k) for k in Fact.model_fields if k != "quantity")
        comparable = all(getattr(b, k) == v for k, v in wanted.fields().items() if k != "quantity")
        if same and comparable and strictly_between(a.quantity, b.quantity, q):
            gap = abs(q - b.quantity)
            distance = (
                f"{gap} {b.unit}{'s' if gap != 1 else ''}" if b.unit else f"{b.currency} {gap:,}"
            )
            direction = "short of" if q > b.quantity else "above"
            return (
                "partial",
                f"The draft moved from {a.quantity} to {describe(b)}, {distance} {direction} the requested {q}.",
            )
    differing = [k for k, v in wanted.fields().items() if getattr(b, k) != v]
    if differing and describe(b) == describe(wanted):
        key = differing[0]
        return "not_implemented", (
            f"The {key.replace('_', ' ')} differs. Requested {getattr(wanted, key)}, "
            f"found {getattr(b, key)}."
        )
    return (
        "not_implemented",
        f"The revised draft specifies {describe(b)}. The request calls for {describe(wanted)}.",
    )


def assess(lines, findings):
    index = {f.topic: f for f in findings}
    rows = [parse_line(i, line, index) for i, line in enumerate(lines, 1)]
    for r in rows:
        if r.operation == "unclear":
            continue
        if any(
            s.topic == r.topic and s.operation != "unclear" and not compatible(r, s) for s in rows
        ):
            r.reason = "These instructions conflict. Specify one consistent target."
        else:
            r.outcome, r.reason = judge(r, index[r.topic])
    return rows
