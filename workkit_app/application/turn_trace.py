"""Local, bounded audit of returned knowledge. No user or assistant messages."""

import json
import sqlite3
import time
from typing import Any

from workkit_app.application import project_portrait as portrait
from workkit_app.domain.identity import digest
from workkit_app.domain.privacy import PRIVATE, SECRET


def snapshot(db: sqlite3.Connection, scope: str) -> dict[str, str]:
    pack = portrait.value(db, "local.reader." + scope) or {}
    return {
        digest(p["id"])[:24]: digest(p["summary"])
        for p in pack.get("pages", [])
        if not p.get("stale") and p.get("group") not in ("源码目录", "测试记录", "会话沉淀")
    }


def recent(db: sqlite3.Connection, scope: str) -> list[dict[str, Any]]:
    if (
        not portrait.enabled(db, scope)
        or not db.execute("select 1 from sqlite_master where name='local_turn_trace'").fetchone()
    ):
        return []
    return [
        json.loads(r[0])
        for r in db.execute(
            "select body from local_turn_trace where scope=? order by rowid desc limit 60", (scope,)
        )
    ]


def record(db: sqlite3.Connection, scope: str, key: str, **fields: Any) -> None:
    if not key or not portrait.enabled(db, scope):
        return
    db.execute(
        "create table if not exists local_turn_trace(scope text, id text,body text,primary key(scope,id))"
    )
    old = db.execute(
        "select body from local_turn_trace where scope=? and id=?", (scope, key)
    ).fetchone()
    row = json.loads(old[0]) if old else {}
    if "sid" in fields:
        if row:
            return
        row = dict(at=int(time.time()), turn=key[:10], before=snapshot(db, scope))
    elif not row:
        return
    if "status" in fields:
        before = row["before"]
        current = snapshot(db, scope)
        row["changes"] = {
            k: ("失效" if k not in current else "新增" if k not in before else "更新")
            for k in sorted(before.keys() | current.keys())
            if current.get(k) != before.get(k)
        }
        row["revision"] = (portrait.value(db, "local.reader." + scope) or {}).get("rev", "")[:10]
    row.update(fields)
    db.execute(
        "insert into local_turn_trace values(?,?,?) on conflict(scope,id) do update set body=excluded.body",
        (scope, key, json.dumps(row, ensure_ascii=False)),
    )
    db.execute(
        "delete from local_turn_trace where rowid in (select rowid from local_turn_trace where scope=? order by rowid desc limit -1 offset 60)",
        (scope,),
    )


def evidence_rows(lines: list[str], context: str) -> list[dict[str, Any]]:
    sent = set(context.splitlines())
    return [
        dict(
            text="已隐去敏感内容" if SECRET.search(x) or PRIVATE.search(x) else x[:480],
            sent=json.dumps(x, ensure_ascii=False) in sent,
        )
        for x in lines[:12]
    ]
