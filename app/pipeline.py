from time import perf_counter
from uuid import uuid4

import httpx

from . import provider
from .compare import compare, retrieve, unexpected, verify
from .extract import extract
from .requests import assess
from .schemas import Problem, Report, Summary, now


def analyze(files, names, lines, mode, consent, config, max_pages, transport=None):
    if mode == "assisted" and not (config.ready and consent):
        raise Problem(
            "consent",
            "Assisted mode requires a configured provider and permission for this run.",
            "mode",
            "Choose local mode or enable assisted analysis and confirm.",
            409,
        )
    start = perf_counter()
    uid = uuid4().hex
    docs, sources = extract(files, names, uid, max_pages)
    warnings = []
    for d in docs:
        if not d.reliable:
            warnings.append(
                f"{d.name} contains uncertain section boundaries. Verify missing clauses manually."
            )
    index = retrieve(docs, sources)
    findings = compare(index, docs)
    verify(findings, index, sources)
    checks = []
    model = tokens = None
    used = "local"
    if mode == "assisted":
        items = provider.candidates(findings)
        if not items:
            warnings.append("No supported deadline passages to send. Local analysis only.")
        else:
            try:
                checks, tokens = provider.crosscheck(items, config, transport)
                used = "assisted"
                model = config.model
                uncertain = {c.topic for c in checks if c.result != "agrees"}
                if uncertain:
                    warnings.append(
                        "The second extraction did not confirm every term. Check flagged passages manually."
                    )
            except (
                httpx.HTTPError,
                ValueError,
                IndexError,
                KeyError,
                TypeError,
                AttributeError,
                RecursionError,
            ):
                uncertain = {t for t, _ in items}
                warnings.append(
                    "Assisted check unavailable or unverified. Local fallback retained the evidence. Review deadline findings."
                )
            for f in findings:
                if f.topic in uncertain:
                    f.status = "needs_review"
                    f.reason = (
                        "The assisted check could not confirm this reading. Local analysis: "
                        + f.reason
                    )
    requests = assess(lines, findings)
    extra = unexpected(findings, requests)
    topics = list(dict.fromkeys(x.topic for x in extra))
    summary = Summary(
        total=len(requests),
        unexpected=len(topics),
        differences=sum(bool(f.changed_fields) for f in findings),
        **{
            key: sum(r.outcome == key for r in requests)
            for key in ("implemented", "partial", "not_implemented", "needs_review")
        },
    )
    return Report(
        id=uid,
        created_at=now(),
        names=names,
        mode_requested=mode,
        mode_used=used,
        model=model,
        tokens=tokens,
        model_checks=checks,
        documents=docs,
        warnings=warnings,
        findings=findings,
        requests=requests,
        unexpected_topics=topics,
        unexpected_changes=extra,
        summary=summary,
        elapsed_ms=round((perf_counter() - start) * 1000),
    )
