"""Explicitly install or check optional MiniLM weights outside the source tree."""

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.retrieval import ASSETS, REVISION, check_asset, encoder  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    origin = parser.add_mutually_exclusive_group()
    origin.add_argument("--download", action="store_true")
    origin.add_argument("--from-dir", type=Path)
    args = parser.parse_args()
    target = Path.home() / ".cache" / "clausetrace" / "minilm"
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    base = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}"
    with tempfile.TemporaryDirectory(dir=target) as stage:
        for name, (remote, _) in ASSETS.items():
            file = target / name
            if file.exists():
                check_asset(file)
                continue
            tmp = Path(stage) / name
            if args.from_dir:
                shutil.copyfile(args.from_dir / name, tmp)
            elif args.download:
                with httpx.stream(
                    "GET", base + "/" + remote, follow_redirects=True, timeout=90, trust_env=False
                ) as response:
                    response.raise_for_status()
                    with tmp.open("wb") as out:
                        for chunk in response.iter_bytes():
                            out.write(chunk)
                            if out.tell() > 32 * 1024 * 1024:
                                raise SystemExit("Unexpected asset size.")
            else:
                raise SystemExit("Missing MiniLM files. Pass --download to retrieve them.")
            check_asset(tmp)
            tmp.replace(file)
    encoder(target)
    print("MiniLM verified and loaded from", target)


if __name__ == "__main__":
    main()
