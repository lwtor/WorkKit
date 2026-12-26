"""Compatibility launcher for workkit."""

import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    # Legacy Windows Codex cache can hold a separate copy of this launcher.
    if not (root / "workkit_app").is_dir() and sys.platform == "win32":
        root = Path.home() / ".workkit" / "runtime"
    sys.path.insert(0, str(root))
    from workkit_app.interfaces.hook import main as run_entry

    return run_entry()


if __name__ == "__main__":
    raise SystemExit(main())
