"""Sandbox entrypoint: copy the bind receipt to /output (stdlib only)."""
import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    src = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot")) / "PREDICTED.json"
    out = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(src, out / "PREDICTED.json")
    except OSError as exc:
        print(f"copy failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
