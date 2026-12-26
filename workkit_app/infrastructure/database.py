"""SQLite initialization for local workspaces."""

import sqlite3
from pathlib import Path

from workkit_app.infrastructure.migrations import migrate


def connect(home: Path) -> sqlite3.Connection:
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(home / "state.sqlite", timeout=2)
    try:
        db.execute("pragma journal_mode=WAL")
        migrate(db)
    except BaseException:
        db.close()
        raise
    return db
