"""Local transcript discovery and explicit, revision-bound imports."""

import json
import re
import time
from collections.abc import Iterator
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from workkit_app.application import sessions as wk
from workkit_app.diagnostics import ValidationError
from workkit_app.infrastructure.persistence import memory_repository as memories
from workkit_app.infrastructure.persistence import task_repository as tasks
from workkit_app.infrastructure.transcripts import discover as discover
from workkit_app.infrastructure.transcripts import lookup, user_messages

MARKED = re.compile(r"(新建任务|约束|待办|决策|下一步|进度)[：:]\s*(.+)")
HINTS = (
    ("下一步", r"^(?:接下来|下一步|下一阶段|明天)(?:请|要|先|再|需要|继续|安排|做|，)"),
    (
        "进度",
        r"^(?:目前|现在|我|我们)?(?:已经|已)(?:完成|修复|实现|验证|提交|上线|整理|处理|确认|通过)",
    ),
    (
        "偏好",
        r"^(?:请|希望你|我希望|我习惯|我喜欢)?(?:始终|默认|每次都|统一用|统一使用|优先使用|使用中文|用中文)",
    ),
    (
        "任务",
        r"^(?:请|帮我|麻烦你|请帮我)?(?:实现|整理|创建|生成|优化|修复|开发|设计|检查|重构|编写|改进|添加|更新|规划)",
    ),
)


def classify(text: str) -> tuple[str, str]:
    marked = MARKED.fullmatch(text)
    if marked:
        return ("任务" if marked[1] == "新建任务" else marked[1]), marked[2].strip()
    if text.endswith(("?", "？", "吗", "么")) or wk.TRANSFORM.search(text):
        return "消息", text
    pref = wk.extract(text)
    if pref:
        return "偏好", pref[1]
    for kind, pattern in HINTS:
        if re.search(pattern, text):
            return kind, text
    return "消息", text


def candidates(file: Path) -> Iterator[tuple[str, str]]:
    seen = set()
    for raw in user_messages(file):
        text = raw.strip()
        if (
            not 4 <= len(text) <= 1200
            or any(
                x in text
                for x in (
                    "<",
                    ">",
                    "不要记",
                    "不要存",
                    "不要保存",
                    "只用本次",
                    "只根据本次",
                    "\x00",
                    "```",
                )
            )
            or wk.PRIVATE.search(text)
            or wk.SECRET.search(text)
        ):
            continue
        lines = text.splitlines()
        for line in lines:
            line = line.strip()
            if len(line) > 300 or (len(lines) > 1 and not MARKED.fullmatch(line)):
                continue
            kind, body = classify(line)
            if not body or (kind, body) in seen:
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
        for target in dict.fromkeys(
            [kind, "任务", "进度", "下一步", "偏好", "待办", "决策", "约束"]
        ):
            if target == "消息":
                continue
            choice = token if target == kind else token + ":" + target
            choices[target] = choice
            items[choice] = dict(kind=target, body=body[:40] if target == "任务" else body)
        preview.append(dict(token=token, kind=kind, body=body, choices=choices))
    if selected is None:
        prior = tasks.details(db, scope, task).fetchone()
        return dict(
            project=meta["project"],
            items=preview,
            existing=prior[0] if prior else None,
            archived=bool(prior and prior[1]),
        )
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
    added = 0
    has_task = any(r["kind"] != "偏好" for r in rows)
    if has_task:
        if existing and not tasks.active(db, scope, task).fetchone():
            raise ValidationError("此会话的任务已归档，请先重新打开任务")
        if not existing and not titles:
            raise ValidationError("请为进度等记录选一个任务标题")
        if not existing:
            tasks.ensure(db, scope, task)
            tasks.set_title(db, scope, task, titles[0])
            added += 1
    changed = False
    for r in rows:
        kind = r["kind"]
        if kind == "偏好":
            if not memories.has_policy(db, scope, r["body"]).fetchone():
                wk.save(db, scope, "policy", "pref", r["body"])
                added += 1
        elif (
            kind != "任务"
            and not db.execute(
                "select 1 from events where scope=? and sid=? and kind=? and body=?",
                (scope, task, kind, r["body"]),
            ).fetchone()
        ):
            wk.save(db, scope, task, kind, r["body"])
            added += 1
            changed = True
    if has_task and (changed or not existing):
        tasks.touch(db, scope, task, time.time_ns())
    return dict(
        ok=True,
        added=added,
        skipped=len(rows) - added,
        target=dict(scope=scope, task=task) if has_task else None,
    )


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
            rows.append(
                dict(
                    **meta,
                    headline=title[:60],
                    count=len(items),
                    kinds=sorted({kind for kind, _ in items if kind != "消息"}),
                )
            )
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
