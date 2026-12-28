"""Collect only local project evidence, never command text or tool output."""

import json
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

from workkit_app.infrastructure.transcripts import short_lines

CD = re.compile(
    r"""(?im)(?:^|[;&\n])\s*(?:set-location|cd|chdir|git\s+(?-i:-C))\s+(?:(?:-literalpath|-path|/d)\s+)?(?:"([^"]+)"|'([^']+)'|([^\s;&|]+))"""
)


def normalized(value: str) -> str:
    return os.path.normcase(os.path.normpath(value))


def thread_id(file: Path) -> str:
    try:
        with file.open("rb") as stream:
            header = json.loads(stream.readline(1 << 20))["payload"]
        sid = header.get("id") or header.get("session_id")
        return sid if isinstance(sid, str) else ""
    except (OSError, ValueError, AttributeError, KeyError, TypeError, RecursionError):
        return ""


def evidence(file: Path, roots: tuple[str, ...]) -> tuple[str, str, dict[str, int]]:
    try:
        st = file.stat()
        return scan(file, st.st_mtime_ns, st.st_size, roots)
    except (ValueError, OSError, TypeError, RecursionError):
        return "", "", {}


@lru_cache(maxsize=512)
def scan(
    file: Path, stamp: int, size: int, roots: tuple[str, ...]
) -> tuple[str, str, dict[str, int]]:
    rows = short_lines(file)
    header = json.loads(next(rows, b"{}")).get("payload", {})
    sid = header.get("id") or header.get("session_id")
    parent = header.get("parent_thread_id")
    hits: Counter[str] = Counter()
    for raw in rows:
        if (
            b"item_completed" not in raw
            and b"patch_apply_end" not in raw
            and b"exec_command_end" not in raw
        ):
            continue
        try:
            row = json.loads(raw)
            if row.get("type") != "event_msg":
                continue
            payload = row["payload"]
            item = payload.get("item", payload)
            kind = item.get("type")
            paths = []
            weight = 1
            if kind in ("CommandExecution", "exec_command_end") and item.get("exit_code") == 0:
                command = item.get("command")
                script = command[-1] if isinstance(command, list) and command else command
                if isinstance(script, str):
                    paths = [next(g for g in m.groups() if g) for m in CD.finditer(script)]
                if isinstance(command, list) and command[:2] == ["git", "-C"] and len(command) > 2:
                    paths.append(command[2])
                if not paths:
                    paths.append(item.get("cwd"))
            elif kind in ("FileChange", "patch_apply_end") and (
                item.get("success") is True or item.get("status") == "completed"
            ):
                weight = 2
                changes = item.get("changes", {})
                paths = (
                    list(changes) if isinstance(changes, dict) else [c.get("path") for c in changes]
                )
            else:
                continue
            matched = set()
            for value in paths:
                if isinstance(value, str) and value.startswith("file:///"):
                    value = unquote(urlsplit(value).path)
                    if os.name == "nt" and re.match(r"^/[A-Za-z]:/", value):
                        value = value[1:]
                if not isinstance(value, str) or not os.path.isabs(value):
                    continue
                path = normalized(value)
                for root in roots:
                    if path == root or path.startswith(root + os.sep):
                        matched.add(root)
                        break
            hits.update({r: weight for r in matched})
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            continue
    return (
        sid if isinstance(sid, str) else "",
        parent if isinstance(parent, str) else "",
        dict(hits),
    )
