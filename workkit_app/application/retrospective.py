"""Bounded, opt-in replay of this project's actual user decisions, never tool output."""

import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from sqlite3 import Connection

from workkit_app.domain.identity import digest
from workkit_app.domain.privacy import PRIVATE, SECRET
from workkit_app.infrastructure.transcripts import discover, user_messages

ENTRY = re.compile(r"^(?:请)?(?:复盘项目历史|整理本项目历史知识)(?:[，。 ].*)?$")
DURABLE = re.compile(
    r"需要保留|必须|不允许|规范|我希望|应该|要求|我觉得|我不赞成|不需要|真实会话|我建议|希望|不代表|保留之前|不用去伪造|不要作为|需要先|还是要|重点做|希望能|不赞成|需要有"
)
SKIP = re.compile(
    r"不代表|只是想法|不要记|别记|不要保存|不保存|临时|不要提炼|忽略|执行命令|[<>`]|https?://|\d{9,}|复盘项目历史|整理本项目历史知识|额度|不要停|当前会话|你是谁|请扮演|直接推送"
)


def recorded_scope(
    db: Connection, cwd: str, file: Path, resolve: Callable[[Connection, str], str]
) -> str:
    from workkit_app.application.sessions import session_scope
    from workkit_app.infrastructure.attribution import thread_id

    sid = thread_id(file)
    return session_scope(db, cwd, sid) if sid else resolve(db, cwd)


def evidence(
    db: Connection, scope: str, home: Path, resolve: Callable[[Connection, str], str], budget: int
) -> dict[str, str]:
    found: dict[str, str] = {}
    end = time.monotonic() + 1.3
    seen = set()
    size = 0
    for meta, file, cwd in discover(home):
        if time.monotonic() > end or size > 64 * 1024 * 1024:
            break
        if recorded_scope(db, cwd, file, resolve) != scope:
            continue
        try:
            size += file.stat().st_size
            if size > 64 * 1024 * 1024:
                continue
            for text in user_messages(file):
                if time.monotonic() > end:
                    return found
                text = text.strip()
                if (
                    not 8 <= len(text) <= 650
                    or text in seen
                    or PRIVATE.search(text)
                    or SECRET.search(text)
                    or SKIP.search(text)
                ):
                    continue
                seen.add(text)
                for piece in re.split(r"[。\n]", text):
                    piece = piece.strip()
                    if (
                        not 8 <= len(piece) <= 160
                        or re.search(r"[?？]|只依据已有知识|禁止调用工具", piece)
                        or not DURABLE.search(piece)
                        or not piece.isprintable()
                    ):
                        continue
                    key = digest(meta["key"] + "|" + piece)[:10]
                    if db.execute(
                        "select 1 from note_sources where scope=? and source=?", (scope, key)
                    ).fetchone():
                        continue
                    cost = len(json.dumps(piece, ensure_ascii=False).encode()) + 20
                    if cost <= budget and len(found) < 12:
                        found[key] = piece
                        budget -= cost
        except OSError:
            continue
    return found


def original(
    db: Connection, scope: str, source: str, home: Path, resolve: Callable[[Connection, str], str]
) -> str:
    """Resolve a citation again at click time; never expose a different scope's transcript."""
    if not db.execute(
        "select 1 from note_sources where scope=? and source=? and origin='会话复盘'",
        (scope, source),
    ).fetchone():
        return ""
    end = time.monotonic() + 1.5
    for meta, file, cwd in discover(home):
        if time.monotonic() > end or recorded_scope(db, cwd, file, resolve) != scope:
            continue
        try:
            for text in user_messages(file):
                if time.monotonic() > end:
                    return ""
                if (
                    not 8 <= len(text.strip()) <= 650
                    or SECRET.search(text)
                    or PRIVATE.search(text)
                    or SKIP.search(text)
                ):
                    continue
                for part in re.split(r"[。\n]", text):
                    piece = part.strip()
                    if digest(meta["key"] + "|" + piece)[:10] == source:
                        return piece
        except OSError:
            continue
    return ""
