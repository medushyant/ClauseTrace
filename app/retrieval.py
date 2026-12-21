"""Local passage ranking. Never use a similarity score as a fact or a verdict."""

import hashlib
import re
from functools import lru_cache
from importlib.util import find_spec
from threading import BoundedSemaphore

from .facts import possible_continuation, topics
from .schemas import Discovery, Topic

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
ASSETS = {
    "tokenizer.json": (
        "tokenizer.json",
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
    "model.onnx": (
        "onnx/model_qint8_arm64.onnx",
        "4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474",
    ),
}
LOCK = BoundedSemaphore(1)


def available(config):
    path = config.minilm
    return bool(
        path
        and all((path / name).is_file() for name in ASSETS)
        and all(find_spec(name) for name in ("numpy", "onnxruntime", "tokenizers"))
    )


def check_asset(path):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ASSETS[path.name][1]:
            raise ValueError("Incorrect MiniLM asset")


@lru_cache(maxsize=1)
def encoder(directory):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    for name in ASSETS:
        check_asset(directory / name)
    ort.disable_telemetry_events()
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.enable_truncation(max_length=256, stride=24)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    model = ort.InferenceSession(
        str(directory / "model.onnx"), sess_options=opts, providers=["CPUExecutionProvider"]
    )
    return tokenizer, model


def rank(query, sources, config):
    """Return each passage's best cosine over its overlapping 256-token windows."""
    import numpy as np

    with LOCK:
        tokenizer, model = encoder(config.minilm)
        names = [x.name for x in model.get_inputs()]

        def vector(tokens):
            data = {
                "input_ids": tokens.ids,
                "attention_mask": tokens.attention_mask,
                "token_type_ids": tokens.type_ids,
            }
            feeds = {k: np.asarray([data[k]], dtype=np.int64) for k in names}
            v = model.run(None, feeds)[0][0].mean(axis=0)
            return v / max(float(np.linalg.norm(v)), 1e-8)

        anchor = vector(tokenizer.encode(query))
        scores = {}
        for s in sources:
            first = tokenizer.encode(s.quote)
            scores[s.id] = max(float(vector(t) @ anchor) for t in [first, *first.overflowing])
        return scores


def attach(index, source, topic, method, signal, discoveries):
    side = index[topic][source.version]
    if source not in side:
        side.append(source)
        discoveries.append(
            Discovery(source_id=source.id, topic=topic, method=method, signal=signal)
        )


def expand(index, sources, config, semantic, warnings):
    discoveries = []
    scores = {}
    direct = index[Topic.renewal]["v1"]
    if semantic and sources:
        query = (
            direct[0].quote
            if direct
            else "This agreement renews automatically each year unless either party opts out."
        )
        try:
            scores = rank(query, sources, config)
        except Exception:
            # Native inference can fail independently from PDF extraction.
            warnings.append(
                "Local semantic search was unavailable. Check possible removals manually."
            )
    for s in sources:
        if possible_continuation(s.heading + " " + s.quote):
            attach(
                index,
                s,
                Topic.renewal,
                "phrase",
                "Possible continuation in different words",
                discoveries,
            )
        elif (
            scores.get(s.id, 0) >= 0.46
            and re.search(
                r"\b(?:years?|yearly|months?|annual\w*|periods?|anniversar\w*|another|successive|new term|recurr\w*)\b",
                s.quote,
                re.I,
            )
            and re.search(
                r"\b(?:agreement|subscription|contract|parties|term|anniversary)\b", s.quote, re.I
            )
            and not re.search(
                r"\b(?:support|insurance|retention|confidential\w*|invoice\w*|archiv\w*|warranty|terminat\w*|assign\w*|liability)\b",
                s.quote,
                re.I,
            )
            and not re.search(
                r"\b(?:fees?|prices?|charges?)\b.{0,40}\b(?:review\w*|adjust\w*|index\w*)\b"
                r"|\b(?:does|will|shall) not continue[. ]*$",
                s.quote,
                re.I,
            )
        ):
            attach(
                index, s, Topic.renewal, "minilm", "Related wording found by MiniLM", discoveries
            )
    return discoveries, scores


def refresh_coverage(docs, sources, index):
    selected = {s.id for sides in index.values() for spans in sides.values() for s in spans}
    for doc in docs:
        doc.unmatched = [s for s in sources if s.version == doc.version and s.id not in selected]
        doc.candidates = doc.passages - len(doc.unmatched)


def catalog(report):
    """Rebuild only this snapshot's sources, including every unmatched passage."""
    rows = [s for f in report.findings for s in f.v1 + f.v2]
    rows.extend(s for d in report.documents for s in d.unmatched)
    return {s.id: s for s in rows}


def select_passages(sources, limit=14, budget=12000):
    chosen = {}
    for s in sources:
        if len(chosen) >= limit:
            break
        if s.id in chosen or len(s.quote) + len(s.heading) > budget:
            continue
        chosen[s.id] = s
        budget -= len(s.quote) + len(s.heading)
    return list(chosen.values())


def search(report, question, config):
    """Combine checklist-independent document signals with a report-local query."""
    sources = list(catalog(report).values())
    question_text = question.text.lower()
    relevant = set(topics(question_text))
    unexpected = re.search(
        r"unexpected|unrequested|didn.t ask|without (?:my|our)|other changes", question_text
    )
    changes = re.search(
        r"\b(?:what (?:has )?changed|(?:key|main|major|significant|all|the) (?:changes|differences)|"
        r"list (?:the )?changes|what.s (?:new|different))\b",
        question_text,
    )
    if unexpected:
        extra = set(report.unexpected_topics)
        relevant = relevant & extra if relevant else extra
        if not relevant:
            return [], False, "No matching unexpected changes were recorded for this comparison."
    elif re.search(r"conflict|disagree|contradict", question_text):
        relevant.update(f.topic for f in report.findings if f.status == "needs_review")
    elif changes and not relevant:
        relevant = {
            f.topic for f in report.findings if f.changed_fields or f.status == "needs_review"
        }
        if not relevant:
            return [], False, "No changes or unresolved topics were recorded."
    priority = {s.id for f in report.findings if f.topic in relevant for s in f.v1 + f.v2}
    words = set(re.findall(r"[a-z0-9]+", question_text)) - set(
        (
            "what does the a an is in this for and to are my i it of how which have was were did "
            "on about do there any me please tell show these can you with from by we our"
        ).split()
    )
    scores = {}
    warning = None
    if question.use_semantic and available(config):
        try:
            scores = rank(question.text, sources, config)
        except Exception:
            warning = "MiniLM was unavailable. Used keyword search."
    elif question.use_semantic:
        warning = "MiniLM is not configured. Used keyword search."

    def score(s):
        overlap = len(
            words.intersection(re.findall(r"[a-z0-9]+", (s.heading + " " + s.quote).lower()))
        )
        return 10 * (s.id in priority) + min(overlap, 5) + 3 * scores.get(s.id, 0)

    ranked = sorted(sources, key=score, reverse=True)
    # Consent changes where a question may be answered, never the search scope.
    # A question without a relevant result must not send a whole short contract.
    overview = re.search(r"\b(?:summari[sz]e|summary|overview)\b", question_text)
    if priority:
        ranked = [s for s in ranked if s.id in priority]
    elif not overview or relevant:
        ranked = [s for s in ranked if score(s) >= 1]
    return select_passages(ranked), bool(scores), warning
