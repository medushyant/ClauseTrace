from .facts import delta, describe, parse_fact, topics
from .schemas import Finding, Topic, Unexpected


def retrieve(docs, sources):
    """Inspect all spans, including related continuations. Never use a top-k cutoff."""
    index = {t: {"v1": [], "v2": []} for t in Topic}
    groups = {}
    for s in sources:
        key = (s.version, s.section or s.id, s.heading)
        groups.setdefault(key, []).append(s)
    for (side, _, heading), group in groups.items():
        doc = docs[0 if side == "v1" else 1]
        matches = topics(heading + " " + " ".join(s.quote for s in group))
        if not matches:
            doc.unmatched.extend(group)
        else:
            doc.candidates += len(group)
        for t in matches:
            index[t][side].extend(group)
    return index


def interpret(topic, spans):
    groups = {}
    for s in spans:
        groups.setdefault((s.section or s.id, s.heading), []).append(s.quote)
    facts = [parse_fact(topic, " ".join(parts), heading) for (_, heading), parts in groups.items()]
    if not facts:
        return None, None
    if None in facts:
        return None, "The wording, quantity or scope could not be resolved. Check the cited text."
    if any(f != facts[0] for f in facts):
        scope = {(f.party, f.scope) for f in facts}
        reason = (
            "Different parties or scopes need separate checks"
            if len(scope) > 1
            else "Conflicting terms for the same scope"
        )
        values = list(dict.fromkeys(map(describe, facts)))
        return None, reason + (
            " include " + " and ".join(values[:4]) if len(values) > 1 else ""
        ) + ". Check every cited passage."
    return facts[0], None


def compare(index, docs):
    results = []
    for topic, sides in index.items():
        a, err1 = interpret(topic, sides["v1"])
        b, err2 = interpret(topic, sides["v2"])
        fields = []
        if err1 or err2:
            status, reason = "needs_review", err1 or err2
        elif any(not doc.reliable and not sides[doc.version] for doc in docs):
            status, reason = (
                "needs_review",
                "Uncertain section boundaries prevent a reliable absence check.",
            )
        elif a and b:
            fields = [k for k in type(a).model_fields if getattr(a, k) != getattr(b, k)]
            if fields:
                status = "changed"
                reason = (
                    f"Changed from {describe(a)} to {describe(b)}."
                    if describe(a) != describe(b)
                    else " ".join(delta(k, a, b) for k in fields)
                )
            else:
                status, reason = (
                    "unchanged",
                    f"Both drafts specify {describe(a)}. The supported fields match.",
                )
        elif a or b:
            status = "removed" if a else "added"
            fields = ["presence"]
            reason = f"{describe(a or b)} appears only in the {'original' if a else 'revised'} draft. All pages were checked."
        else:
            status, reason = "absent", "Not found in either draft after checking all pages."
        results.append(
            Finding(
                topic=topic,
                status=status,
                reason=reason,
                changed_fields=fields,
                before=a,
                after=b,
                **sides,
            )
        )
    return results


def verify(findings, index, sources):
    """Require exact structured provenance, including the entire conflicting set."""
    catalog = {s.id: s for s in sources}
    for f in findings:
        for key in ("v1", "v2"):
            rows = getattr(f, key)
            if rows != index[f.topic][key] or any(
                catalog.get(s.id) != s or s.version != key or not s.quote.strip() for s in rows
            ):
                raise ValueError("Evidence integrity check failed")
        f.source_matched = bool(f.v1 or f.v2)


def unexpected(findings, requests):
    if not requests:
        return []
    result = []
    for f in findings:
        authorized = set()
        for r in requests:
            if r.topic != f.topic or r.outcome == "needs_review":
                continue
            if f.status == "removed" and r.operation == "delete":
                authorized.add("presence")
            if r.operation in ("preserve", "delete") or not r.target or not f.after:
                continue
            if f.status == "added" and r.operation in ("set", "add") and r.outcome == "implemented":
                authorized.add("presence")
            for key, wanted in r.target.fields().items():
                if wanted == getattr(f.after, key):
                    authorized.add(key)
                elif key == "quantity" and r.outcome == "partial":
                    authorized.add(key)
                elif key == "rule" and r.operation == "disable" and r.outcome == "implemented":
                    authorized.add(key)
            if (
                r.operation == "disable"
                and r.outcome == "implemented"
                and f.before
                and f.before.rule == "automatic"
            ):
                authorized.update(
                    k
                    for k in ("quantity", "unit", "opt_out")
                    if getattr(f.after, k) in (False, None)
                )
        for key in f.changed_fields:
            if key not in authorized:
                reason = f.reason if key == "presence" else delta(key, f.before, f.after)
                result.append(
                    Unexpected(
                        topic=f.topic, field=key, reason=reason, sources=[s.id for s in f.v1 + f.v2]
                    )
                )
    return result
