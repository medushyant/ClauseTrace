import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from .schemas import Document, Problem, Source

NUMBER = re.compile(r"^(?:section\s+|§\s*)?(\d{1,3}(?:\.\d+)*)(?:[.):]|\s+-)?\s+(.+)$", re.I)
PAGE = re.compile(r"^(?:.{0,105}\bpage\s+)?\d+(?:\s*(?:of|/)\s*\d+)?$", re.I)


def segment(pages, side, uid):
    """Keep page-local bodies. Repeated margin labels cannot remove numbered clauses."""
    margins = Counter()
    for page in pages:
        margins.update(
            {
                s
                for y, s in page
                if (y < 0.2 or y > 0.91)
                and len(s) < 100
                and not NUMBER.match(s)
                and not re.search(r"[.;!?]$|\d+\s+(days?|months?|years?)", s, re.I)
            }
        )
    spans = []
    reliable = True
    section = None
    heading = ""
    body = []

    def emit(n):
        if body:
            seq = len(spans) + 1
            spans.append(
                Source(
                    id=f"{uid}:{side}:p{n}:s{section or '-'}:{seq}",
                    version=side,
                    page=n,
                    section=section,
                    heading=heading,
                    quote=" ".join(body),
                )
            )
            body.clear()

    for n, blocks in enumerate(pages, 1):
        start = len(spans)
        for y, block in blocks:
            if ((y < 0.2 or y > 0.91) and margins[block] > 1) or (
                (y < 0.1 or y > 0.85) and PAGE.fullmatch(block)
            ):
                continue
            for line in block.splitlines():
                line = line.strip()
                if not line:
                    continue
                m = NUMBER.match(line)
                # A wrapped amount can start a new line, even on a new page.
                if not m or re.match(
                    r"^\d+\s+(?:(?:calendar|business|working)\s+)?(?:days?|months?|years?|weeks?)\b",
                    line,
                    re.I,
                ):
                    body.append(line)
                    continue
                if heading and not body and (not spans or spans[-1].section != section):
                    reliable = False
                emit(n)
                section, title = m.groups()
                parts = re.split(r"(?::\s+|[.]\s+(?=[A-Z])| [–—] )", title, maxsplit=1)
                if len(parts) == 2 and len(parts[0].split()) <= 8:
                    heading = parts[0]
                    body.append(parts[1])
                elif (
                    title.endswith((".", ";"))
                    or len(title.split()) > 10
                    or re.search(r"\b(?:shall|must|may|is|are|requires|renews)\b", title, re.I)
                ):
                    heading = ""
                    body.append(title)
                else:
                    heading = title
            if not section:
                emit(n)
        if heading and not body and (len(spans) == start or spans[-1].section != section):
            reliable = False
            body.append(heading)
        emit(n)
        if len(spans) == start:
            raise Problem(
                "empty_page",
                f"No usable body text on page {n} of the {'original' if side == 'v1' else 'revised'} draft.",
                "original" if side == "v1" else "revised",
            )
    if len(spans) > 450 or any(len(s.quote) > 10000 for s in spans):
        raise Problem(
            "length",
            "A draft has too many passages or a very long undivided section.",
            action="Use shorter numbered clauses.",
        )
    return spans, reliable and all(s.section is not None for s in spans)


def extract(files, names, uid, max_pages):
    try:
        proc = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).with_name("parser.py")),
                str(len(files[0])),
                str(max_pages),
                "180000",
            ],
            input=b"".join(files),
            capture_output=True,
            timeout=10,
            check=True,
            env={
                k: os.environ[k]
                for k in ("PATH", "SYSTEMROOT", "TMPDIR", "TEMP")
                if k in os.environ
            },
        )
        pair = json.loads(proc.stdout)
    except (subprocess.SubprocessError, ValueError):
        raise Problem(
            "parse_failed",
            "The reader stopped or exceeded 10 seconds.",
            action="Try a shorter searchable PDF.",
        ) from None
    if isinstance(pair, dict):
        raise Problem("unreadable", **pair)
    docs = []
    sources = []
    for side, pages, name, data in zip(("v1", "v2"), pair, names, files, strict=True):
        spans, reliable = segment(pages, side, uid)
        docs.append(
            Document(
                name=name,
                version=side,
                pages=len(pages),
                passages=len(spans),
                reliable=reliable,
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
        sources.extend(spans)
    return docs, sources
