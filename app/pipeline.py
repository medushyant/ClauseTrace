from time import perf_counter
from uuid import uuid4

import httpx

from . import gemini, provider, retrieval
from .compare import compare, retrieve, unexpected, verify
from .extract import extract
from .requests import assess
from .rules import VERSION
from .schemas import Problem, Report, Summary, now


def analyze(files, names, lines, mode, consent, config, max_pages, transport=None):
    google = gemini.Client(config, consent, transport) if mode == "gemini" else None
    if mode == "semantic" and not retrieval.available(config):
        raise Problem(
            "semantic",
            "The local embedding model is unavailable.",
            "mode",
            "Choose Local or configure MiniLM.",
            409,
        )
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
    semantic = mode in ("semantic", "gemini") and retrieval.available(config)
    discoveries, scores = retrieval.expand(index, sources, config, semantic, warnings)
    used = "semantic" if scores else "local"
    conflicts = set()
    readings = 0
    scanned = 0
    incomplete = semantic and not scores
    if google:
        try:
            scanned, conflicts, readings, missing = gemini.discover(
                google, index, sources, discoveries, scores
            )
            used = "gemini"
            incomplete = scanned < len(sources)
            if incomplete:
                warnings.append(
                    f"Gemini checked {scanned} of {len(sources)} passages. Check possible removals manually."
                )
        except gemini.AIError as e:
            incomplete = True
            warnings.append(str(e) + " " + gemini.FALLBACK)
    retrieval.refresh_coverage(docs, sources, index)
    findings = compare(index, docs)
    for f in findings:
        f.candidate_ids = [c.source_id for c in discoveries if c.topic == f.topic]
        if f.topic in conflicts:
            f.status = "needs_review"
            f.changed_fields = []
            f.reason = "Independent deadline extraction disagreed with the local reading. Check the cited passages."
        elif f.candidate_ids:
            f.status = "needs_review"
            f.changed_fields = []
            f.reason = f"Possible reworded {f.topic.value} clause. Compare the cited passages before deciding whether the term changed or disappeared."
        elif incomplete and (
            f.status == "removed" or (f.status == "absent" and (google or f.topic == "renewal"))
        ):
            f.status = "needs_review"
            f.changed_fields = []
            f.reason = (
                "The additional search was incomplete. Verify any apparent deletion manually."
            )
    verify(findings, index, sources)
    checks = []
    model = tokens = None
    # A provider outage must not turn requested fields into unrelated changes.
    requests = assess(lines, findings)
    extra = unexpected(findings, requests)
    insights = []
    if google:
        if used == "gemini":
            model = config.google_model
            try:
                insights = gemini.digest(google, findings, requests, extra, warnings)
            except gemini.AIError as e:
                warnings.append("Summary unavailable. " + str(e) + " " + gemini.FALLBACK)
            if missing:
                warnings.append(
                    "Gemini omitted deadline readings for "
                    + ", ".join(missing)
                    + ". Verify these local findings."
                )
        tokens = google.tokens or None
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
        pipeline_version=VERSION,
        ai_readings=readings,
        semantic=bool(scores),
        insights=insights,
        discoveries=discoveries,
        ai_passages=scanned,
        documents=docs,
        warnings=warnings,
        findings=findings,
        requests=requests,
        unexpected_topics=topics,
        unexpected_changes=extra,
        summary=summary,
        elapsed_ms=round((perf_counter() - start) * 1000),
    )
