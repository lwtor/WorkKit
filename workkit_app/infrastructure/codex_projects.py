"""Read Codex project names and all roots only. Never open its state for writing."""

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def valid(name: object, path: object) -> bool:
    return (
        isinstance(name, str)
        and bool(name.strip())
        and name.isprintable()
        and isinstance(path, str)
        and path.isprintable()
        and Path(path).is_absolute()
    )


def registered(home: Path) -> list[tuple[str, str]] | None:
    """None means catalog unavailable; an intentionally empty catalog is authoritative."""
    try:
        candidates = [
            p
            for p in home.glob("state_*.sqlite")
            if re.fullmatch(r"state_\d{1,6}", p.stem) and p.is_file() and not p.is_symlink()
        ]
        if candidates:
            file = max(candidates, key=lambda p: int(p.stem[6:]))
            with closing(
                sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.1)
            ) as db:
                db.execute("pragma trusted_schema=off")
                rows = db.execute("""select p.name,r.path from projects p join project_roots r
                   on p.id=r.project_id order by p.position,p.id,r.position""")
                return [(name.strip(), path) for name, path in rows if valid(name, path)]
    except (sqlite3.Error, OSError, ValueError):
        pass
    file = home / ".codex-global-state.json"
    try:
        if file.is_symlink() or file.stat().st_size > 16 * 1024**2:
            return None
        data = json.loads(file.read_bytes())
        items = data["local-projects"]
        if not isinstance(items, dict):
            return None
        result = []
        for key in dict.fromkeys([*data.get("project-order", []), *items]):
            row = items.get(key)
            if not isinstance(row, dict):
                continue
            paths = row.get("rootPaths")
            if isinstance(paths, list):
                for path in paths:
                    if valid(row.get("name"), path):
                        result.append((row["name"].strip(), path))
        return result
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
