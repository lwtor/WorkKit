"""Local append-only knowledge events. Caller owns the write transaction."""

import json
import uuid
from sqlite3 import Connection
from typing import Any

from workkit_app.domain.identity import digest

KINDS = set("项目 模块 功能 条目 需求 事实 约束 决策 实现 符号 证据 验证 问题 经验".split())
PREFIX = "local.kb.events."
Record = dict[str, Any]


def history(db: Connection, scope: str, entity: str) -> list[Record]:
    key = PREFIX + digest(json.dumps([scope, entity])) + "."
    return [
        json.loads(row[0])
        for row in db.execute(
            "select value from sync_config where key glob ? order by key", (key + "*",)
        )
    ]


def append(db: Connection, scope: str, event: Record) -> str:
    """Future bases require redelivery. Divergent past versions never overwrite."""
    if not db.in_transaction:
        raise ValueError("需要写事务")
    fields = (
        "id",
        "project",
        "entity",
        "device",
        "agent",
        "commit",
        "kind",
        "op",
        "title",
        "summary",
    )
    if not scope or any(not isinstance(event.get(k), str) or not event[k].strip() for k in fields):
        raise ValueError("缺少事件字段")
    if (
        event["project"] != scope
        or event.get("visibility") != "local"
        or event["kind"] not in KINDS
    ):
        raise ValueError("范围或类型不匹配")
    base = event.get("base")
    if (
        type(base) is not int
        or base < 0
        or event["op"] not in {"create", "update", "merge", "split", "retire"}
    ):
        raise ValueError("版本或操作无效")
    refs = event.get("evidence")
    if (
        not isinstance(refs, list)
        or not refs
        or any(not isinstance(r, str) or not r.strip() for r in refs)
    ):
        raise ValueError("缺少依据")
    links = event.get("links", [])
    if not isinstance(links, list) or any(
        not isinstance(x, dict)
        or any(not isinstance(x.get(k), str) or not x[k] for k in ("relation", "target"))
        or x["target"] == event["entity"]
        for x in links
    ):
        raise ValueError("关系无效")
    if event["op"] in {"merge", "split"} and not links:
        raise ValueError("缺少关联条目")
    if event.get("result") is not None and (
        event["kind"] != "验证" or event["result"] not in ("通过", "失败", "未验证")
    ):
        raise ValueError("验证状态无效")
    raw = json.dumps(event, ensure_ascii=False, sort_keys=True, allow_nan=False)
    marker = "local.kb.seen." + digest(json.dumps([scope, event["id"]]))
    previous = db.execute("select value from sync_config where key=?", (marker,)).fetchone()
    if previous:
        return "duplicate" if previous[0] == digest(raw) else "conflict"
    versions = history(db, scope, event["entity"])
    if base > len(versions):
        return "pending"
    if (
        base < len(versions)
        or (base == 0) != (event["op"] == "create")
        or (versions and (versions[-1]["kind"] != event["kind"] or versions[-1]["op"] == "retire"))
    ):
        return "conflict"
    key = PREFIX + digest(json.dumps([scope, event["entity"]])) + f".{base + 1:012d}"
    db.execute("insert into sync_config values(?,?),(?,?)", (key, raw, marker, digest(raw)))
    return "applied"


def record_page(
    db: Connection,
    scope: str,
    rev: str,
    page: Record,
    kind: str = "功能",
    proof: list[str] | None = None,
    result: str | None = None,
) -> None:
    entity = page["id"]
    rows = history(db, scope, entity)
    data = dict(
        title=page["title"],
        summary=page["summary"],
        detail=page["detail"],
        reviewed=page.get("reviewed") is True,
        result=result,
        evidence=proof or [r["path"] + "@" + r["blob"] for r in page["entries"]],
        links=[dict(relation="源码", target="file:" + r["path"]) for r in page["entries"]],
    )
    if page.get("rules") or (rows and rows[-1].get("rules")):
        data["rules"] = page.get("rules", [])
    if rows and all(rows[-1].get(k) == v for k, v in data.items()):
        return
    db.execute("insert or ignore into sync_config values('local.kb.device',?)", (uuid.uuid4().hex,))
    device = db.execute("select value from sync_config where key='local.kb.device'").fetchone()[0]
    event = dict(
        id=uuid.uuid4().hex,
        project=scope,
        entity=entity,
        base=len(rows),
        device=device,
        agent="wiki",
        commit=rev,
        kind=kind,
        op="update" if rows else "create",
        visibility="local",
        **data,
    )
    if append(db, scope, event) != "applied":
        raise ValueError("功能页版本冲突")


def render(event: Record, view: str) -> Record:
    fields = {
        "summary": ("entity", "title", "summary", "result", "reviewed", "op"),
        "read": ("entity", "title", "summary", "detail", "links", "result", "reviewed", "op"),
    }
    if view == "full":
        return dict(event)
    return {k: event[k] for k in fields[view] if k in event}
