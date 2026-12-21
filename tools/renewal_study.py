"""Compare rules and local embeddings on a small, visible development set."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from conftest import pdf, post  # noqa: E402

from app.main import create_app  # noqa: E402
from app.provider import Config  # noqa: E402

ORIGINAL = "The term renews automatically for 12 months unless either party opts out."
REWRITES = [
    "The agreement continues for another year unless the customer objects.",
    "The parties remain bound for successive annual terms unless either side gives notice.",
    "Upon expiry, another twelve-month term takes effect unless either party objects.",
    "When the first term expires, another 12 months follow unless a party objects.",
    "Without notice to the contrary, a fresh term of one year takes effect at expiry.",
    "Upon expiry, a further year is automatically added to the contract unless a party opts out.",
    "Silence commits both sides to a further year.",
    "A further twelve-month term takes effect on expiry.",
    "The parties are automatically enrolled for the next year of the agreement.",
    "At the end of this term the parties are committed for another 12 months.",
]
CONTROLS = [
    "Insurance coverage continues for another year unless either party objects.",
    "The supplier must retain archived records for twelve months after the agreement ends.",
    "Support is provided for twelve months after the contract ends.",
    "Confidentiality survives for one year after the contract ends.",
    "The service fee is reviewed every twelve months by the parties.",
    "The contract expires after twelve months and does not continue.",
    "The agreement is for a single term of twelve months.",
    "The parties must meet at least once each year.",
]


def study():
    config = Config()
    config.google_key = config.key = ""
    config.minilm = config.minilm or Path.home() / ".cache" / "clausetrace" / "minilm"
    original = pdf(["1. Renewal", ORIGINAL])
    with TemporaryDirectory() as temp, TestClient(create_app(Path(temp) / "check.db", config)) as c:
        if not c.get("/api/health").json()["semantic"]:
            raise SystemExit("Install the optional dependencies and run tools/setup_minilm.py.")
        for mode in ["local", "semantic"]:
            for group, cases in [("Rewrites", REWRITES), ("Controls", CONTROLS)]:
                flagged = 0
                for text in cases:
                    revised = pdf(
                        ["1. Services", "Support is available by email."], ["4. Duration", text]
                    )
                    response = post(
                        c, [original, revised], "Delete the entire renewal clause.", mode=mode
                    )
                    response.raise_for_status()
                    r = response.json()
                    if r["mode_used"] != mode:
                        raise RuntimeError("Local inference failed.")
                    f = next(x for x in r["findings"] if x["topic"] == "renewal")
                    check = r["requests"][0]["outcome"] == "needs_review" and any(
                        s["quote"] == text and s["page"] == 2 and s["section"] == "4"
                        for s in f["v2"]
                    )
                    flagged += check
                    method = next(
                        (d["method"] for d in r["discoveries"] if d["topic"] == "renewal"), "-"
                    )
                    print(f"{method:8} {r['requests'][0]['outcome']:14} {text}")
                print(f"{mode} | {group} | flagged with correct citation {flagged}/{len(cases)}\n")


if __name__ == "__main__":
    study()
