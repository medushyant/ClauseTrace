"""Start a loopback-only reviewer. Secrets stay out of the web client."""

import argparse
import os
import sys
from getpass import getpass
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    keys = parser.add_mutually_exclusive_group()
    keys.add_argument(
        "--saved-key",
        action="store_true",
        help="Read ~/.config/clausetrace/gemini.key if available.",
    )
    keys.add_argument(
        "--prompt-key", action="store_true", help="Use a hidden prompt for this session only."
    )
    args = parser.parse_args()
    os.chdir(ROOT)
    from app.main import create_app
    from app.provider import Config

    config = Config()
    if args.prompt_key:
        config.google_key = getpass("Gemini API key (blank for local use): ").strip()
    elif args.saved_key and not config.google_key:
        path = Path.home() / ".config" / "clausetrace" / "gemini.key"
        if path.is_file():
            if path.is_symlink() or (
                os.name == "posix"
                and (path.stat().st_mode & 0o077 or path.stat().st_uid != os.getuid())
            ):
                raise SystemExit("The local key file must be private to this account (chmod 600).")
            config.google_key = path.read_text(encoding="utf-8").strip()
    if config.minilm is None:
        config.minilm = Path.home() / ".cache" / "clausetrace" / "minilm"
    uvicorn.run(create_app(config=config), host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
