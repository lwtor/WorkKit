"""Compatibility launcher for sync."""

import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / ".deps"))
    sys.path.insert(0, str(root))
    from workkit_app.application.sync import main as run_entry

    return run_entry()


if __name__ == "__main__":
    raise SystemExit(main())
