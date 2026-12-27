"""Local transcript discovery and explicit, revision-bound imports."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from workkit_app.application import sessions as wk
from workkit_app.diagnostics import ValidationError
from workkit_app.infrastructure.persistence import task_repository as tasks
from workkit_app.infrastructure.transcripts import discover as discover
from workkit_app.infrastructure.transcripts import lookup, user_messages


def candidates(file: Path) -> Iterator[tuple[str, str]]:
    seen = set()
    for text in user_messages(file):
        text = text.strip()
        if (
            not 4 <= len(text) <= 300
            or any(
                x in text
                for x in (
                    "\n",
                    "<",
                    ">",
                    "不要记",
                    "不要存",
                    "\r",
                    "不要保存",
                    "只用本次",
                    "只根据本次",
                )
            )
            or wk.PRIVATE.search(text)
            or wk.SECRET.search(text)
        ):
            continue
        pref = wk.extract(text)
        note = re.fullmatch(r"(约束|待办|决策|下一步|进度)[：:]\s*(.+)", text)
        if pref:
            kind, body = "偏好", pref[1]
        elif note:
            kind, body = note.groups()
        else:
            kind, body = "任务", re.sub("^新建任务[：:] *", "", text)
        if not body.strip() or (kind, body) in seen:
            continue
        seen.add((kind, body))
        yield kind, body


def review(db: Connection, home: Path, key: str, selected: object = None) -> dict[str, Any]:
    if not isinstance(key, str):
        raise ValidationError("无效的会话编号")
    for meta, file, cwd in lookup(home, [key]):
        if meta["key"] == key:
            break
    else:
        raise ValidationError("找不到会话，请刷新")
    scope = wk.project_scope(db, cwd)
    task = wk.digest("history:" + key + scope)[:32]
    items = {}
    preview = []
    for kind, body in candidates(file):
        token = wk.digest(json.dumps([scope, key, kind, body]))
        choices = {}
        for target in dict.fromkeys([kind, "任务", "进度", "下一步", "偏好"]):
            choice = token if target == kind else token + ":" + target
            choices[target] = choice
            items[choice] = dict(kind=target, body=body[:40] if target == "任务" else body)
        preview.append(dict(token=token, kind=kind, body=body, choices=choices))
    if selected is None:
        return dict(project=meta["project"], items=preview)
    if (
        not isinstance(selected, list)
        or not 1 <= len(selected) <= 100
        or not all(isinstance(t, str) and t in items for t in selected)
    ):
        raise ValidationError("请选择 1 至 100 条有效记录，内容变化后请重新预览")
    rows = [items[t] for t in dict.fromkeys(selected)]
    titles = [r["body"] for r in rows if r["kind"] == "任务"]
    if len(titles) > 1:
        raise ValidationError("每个会话只能选择一个任务标题")
    db.execute("begin immediate")
    if wk.project_scope(db, cwd) != scope:
        raise ValidationError("项目映射已变化，请重新预览")
    existing = tasks.title(db, scope, task).fetchone()
    if titles and existing and existing[0] != titles[0]:
        raise ValidationError("已有任务，请取消勾选新标题")
    if any(r["kind"] != "偏好" for r in rows):
        if not existing and not titles:
            raise ValidationError("请为进度等记录选一个任务标题")
        if not existing:
            tasks.ensure(db, scope, task)
            tasks.set_title(db, scope, task, titles[0])
            tasks.touch(db, scope, task, meta["updated"] * 10**9)
    for r in rows:
        kind = r["kind"]
        if kind == "偏好":
            wk.save(db, scope, "policy", "pref", r["body"])
        elif (
            kind != "任务"
            and not db.execute(
                "select 1 from events where scope=? and sid=? and kind=? and body=?",
                (scope, task, kind, r["body"]),
            ).fetchone()
        ):
            wk.save(db, scope, task, kind, r["body"])
    return dict(ok=True)


def summaries(home: Path, keys: object) -> dict[str, Any]:
    """Read a bounded group on request. Never store transcript snippets."""
    if (
        not isinstance(keys, list)
        or not 1 <= len(keys) <= 8
        or not all(isinstance(k, str) for k in keys)
    ):
        raise ValidationError("请选择 1 至 8 个会话")
    available = {m["key"]: (m, p) for m, p, _ in lookup(home, keys)}
    rows = []
    skipped = 0
    for key in dict.fromkeys(keys):
        if key not in available:
            skipped += 1
            continue
        meta, path = available[key]
        try:
            items = list(candidates(path))
        except OSError:
            skipped += 1
            continue
        if items:
            title = next((body for kind, body in items if kind == "任务"), items[0][1])
            rows.append(dict(**meta, headline=title[:60], count=len(items)))
    return dict(rows=rows, skipped=skipped)


def workspace_index(
    db: Connection, home: Path
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Resolve directories once per snapshot. Explicit aliases take precedence."""
    aliases = {
        scope: name for name, scope in db.execute("select alias,scope from projects order by alias")
    }
    scopes: dict[str, str] = {}
    sessions: list[dict[str, Any]] = []
    for meta, _, cwd in discover(home):
        if cwd not in scopes:
            scopes[cwd] = wk.project_scope(db, cwd)
        scope = scopes[cwd]
        aliases.setdefault(scope, meta["project"])
        sessions.append(dict(meta, scope=scope))
    from collections import Counter

    counts = Counter(aliases.values())
    projects = [
        dict(scope=scope, name=name if counts[name] == 1 else f"{name} · {scope[:8]}")
        for scope, name in aliases.items()
    ]
    return sessions, projects


def known_scope(db: Connection, home: Path, scope: str) -> bool:
    return any(p["scope"] == scope for p in workspace_index(db, home)[1])
