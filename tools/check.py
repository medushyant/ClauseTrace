"""Run the same local verification steps as CI, using installed dependencies."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    print("+", *args, flush=True)
    subprocess.run(
        args,
        check=True,
        cwd=ROOT,
        env=dict(
            os.environ,
            OPENAI_API_KEY="",
            GEMINI_API_KEY="",
            GOOGLE_API_KEY="",
            CLAUSE_MINILM_DIR="",
        ),
    )


def python(*args):
    run(sys.executable, *args)


if __name__ == "__main__":
    python("-m", "ruff", "check", ".")
    python("-m", "ruff", "format", "--check", ".")
    python("tools/check_inputs.py")
    run("npm.cmd" if os.name == "nt" else "npm", "--prefix", "web", "run", "build")
    python("-m", "pytest", "-q")
    python("tools/smoke.py")
    python("tools/evaluate.py", "--mode", "local", "--output", "reports/local")
    python("tools/score.py", "reports/local")
    python("tools/baseline.py")
    if "--browser" in sys.argv:
        python("tools/browser.py")
