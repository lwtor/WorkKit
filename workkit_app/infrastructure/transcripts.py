"""Read Codex session metadata and user text without persisting message bodies."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import NotRequired, TypedDict

from workkit_app.domain.identity import digest
from workkit_app.infrastructure.files import linked_path
from workkit_app.infrastructure.repository_identity import fingerprint


class SessionMeta(TypedDict):
    key: str
    project: str
    group: str
    updated: int
    repository: NotRequired[str]


SessionRow = tuple[SessionMeta, Path, str]
# Only paths from the latest complete discovery, never bodies or project labels.
# Replace as a whole so concurrent requests see a consistent snapshot.
_index: tuple[Path | None, dict[str, Path]] = (None, {})


def read_header(home: Path, file: Path) -> SessionRow | None:
    try:
        if linked_path(home, file.relative_to(home)) or not file.is_file():
            return None
        stat = file.stat()
        with file.open("rb") as stream:
            first = json.loads(stream.readline(2**20))
        cwd = first["payload"]["cwd"]
        if (
            first["type"] != "session_meta"
            or not isinstance(cwd, str)
            or "\x00" in cwd
            or not Path(cwd).is_absolute()
        ):
            return None
        meta = SessionMeta(
            key=digest(str(file)),
            project=Path(cwd).name or "/",
            group=digest(cwd)[:12],
            updated=int(stat.st_mtime),
        )
        git = first["payload"].get("git")
        remote = git.get("repository_url") if isinstance(git, dict) else None
        if isinstance(remote, str) and len(remote) <= 2048 and (repo := fingerprint(remote)):
            meta["repository"] = repo
        return meta, file, cwd
    except (ValueError, TypeError, KeyError, OSError, RecursionError):
        return None


def discover(home: Path) -> list[SessionRow]:
    global _index
    rows = [row for file in home.glob("sessions/*/*/*/*.jsonl") if (row := read_header(home, file))]
    rows.sort(key=lambda row: (row[0]["updated"], row[0]["key"]), reverse=True)
    _index = (home, {m["key"]: p for m, p, _ in rows})
    return rows


def lookup(home: Path, keys: list[str]) -> Iterator[SessionRow]:
    indexed_home, index = _index
    if indexed_home != home:
        yield from (r for r in discover(home) if r[0]["key"] in keys)
        return
    for key in dict.fromkeys(keys):
        path = index.get(key)
        if path and (row := read_header(home, path)) and row[0]["key"] == key:
            yield row


def short_lines(file: Path) -> Iterator[bytes]:
    """Skip large tool results without materializing them in memory."""
    limit = 1 << 20
    with file.open("rb") as stream:
        while raw := stream.readline(limit + 1):
            if len(raw) <= limit:
                yield raw
                continue
            while raw and not raw.endswith(b"\n"):
                raw = stream.readline(limit)


def user_messages(file: Path) -> Iterator[str]:
    for raw in short_lines(file):
        try:
            row = json.loads(raw)
            p = row["payload"]
            if (
                row["type"] == "response_item"
                and p.get("role") == "user"
                and p.get("type") == "message"
            ):
                parts = p["content"]
                if len(parts) != 1 or parts[0]["type"] != "input_text":
                    continue
                text = parts[0]["text"]
            elif row["type"] == "event_msg" and p.get("type") == "user_message":
                text = p["message"]
            else:
                continue
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError):
            continue
        if not isinstance(text, str):
            continue
        yield text
