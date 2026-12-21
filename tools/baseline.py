"""Same topic status task with shared retrieval, only literal text comparison."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.compare import retrieve  # noqa: E402
from app.extract import extract  # noqa: E402


def literal(before, after):
    if not before:
        return "added" if after else "absent"
    if not after:
        return "removed"
    equal = sorted(s.quote for s in before) == sorted(s.quote for s in after)
    return "unchanged" if equal else "changed"


def run():
    correct = total = 0
    for case in json.loads((ROOT / "evaluation/cases.json").read_text()):
        folder = ROOT / "examples" / case["id"]
        files = [(folder / f"v{i}.pdf").read_bytes() for i in (1, 2)]
        candidates = retrieve(*extract(files, ("a", "b"), "baseline", 20))
        for topic, sides in candidates.items():
            guess = literal(sides["v1"], sides["v2"])
            total += 1
            if guess == case["changes"][topic]:
                correct += 1
            else:
                print(case["id"], topic.value, guess, "expected", case["changes"][topic])
    print(f"Literal comparison: {correct}/{total} topic statuses")


if __name__ == "__main__":
    run()
