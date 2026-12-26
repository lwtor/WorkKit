"""Compatibility launcher for sync."""

import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / ".deps"))
    sys.path.insert(0, str(root))
    from workkit_app.application.sync import main as run_entry
    from workkit_app.diagnostics import report

    try:
        return run_entry()
    except Exception as exc:
        report("sync", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
