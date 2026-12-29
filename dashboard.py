"""Compatibility launcher for dashboard."""

import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / ".deps"))
    sys.path.insert(0, str(root / ".webdeps"))
    sys.path.insert(0, str(root))
    from workkit_app.infrastructure.desktop import launch

    if launch():
        return
    from workkit_app.interfaces.dashboard import main as run_entry

    return run_entry()


if __name__ == "__main__":
    raise SystemExit(main())
