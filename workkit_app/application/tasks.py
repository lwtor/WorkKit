"""Task lookup, session binding and ordered notes."""

import json
import re
import sqlite3
import time
import uuid
from collections.abc import Iterator
from datetime import date, datetime, timedelta

from workkit_app.infrastructure.persistence import task_repository as task_store

OPEN_TASKS = re.compile(
    r"(?:请|帮我)?(?:列出|查看|显示)(?:最近)?(?:还)?(?:未完成|没有完成)的?(?:任务|工作)[。？]?"
)
PICK = re.compile(r"恢复任务\s+([0-9a-f]{8,64})", re.I)


def task_choices(
    db: sqlite3.Connection, w: str, title: str | None = None, page: int = 1, archived: bool = False
) -> str:
    rows = task_store.choices(db, w, archived, title, (page - 1) * 5).fetchall()
    command = "重开任务" if archived else "恢复任务"
    label = "归档列表" if archived else "任务列表"
    if not rows:
        return "本页没有匹配的任务。"

    def short(name: str) -> str:
        if len(json.dumps(name, ensure_ascii=False).encode()) <= 96:
            return name
        while name and len(json.dumps(name, ensure_ascii=False).encode()) > 90:
            name = name[:-1]
        return name + "…"

    lines = [f"{task[:12]} {short(name)}" for task, name in rows[:5]]
    if len(rows) > 5:
        lines.append(
            f"更多请查{label} {page + 1}" if title is None else "另有同名任务，请查任务列表"
        )
    return f"请用“{command} 编号”选择。\n" + "\n".join(lines)


def resolve(
    db: sqlite3.Connection, w: str, s: str, p: str, writing: bool
) -> tuple[str | None, str | None]:
    # P0.1 did not distinguish generated progress from genuine notes.
    # Only import legacy tasks backed by user-authored constraints or todos.
    task_store.import_legacy(db, w)
    link = task_store.bound(db, s, w).fetchone()
    first = p.splitlines()[0]
    dated = re.fullmatch(
        r"(?:请|帮我)?(?:继续|恢复|接着)(今天|昨天|前天)的?(?:工作|任务)[。！]?", p
    )
    if dated:
        day = date.today() - timedelta(days=("今天", "昨天", "前天").index(dated[1]))

        def midnight(day: date) -> int:
            return int(datetime.combine(day, datetime.min.time()).timestamp()) * 1_000_000_000

        rows = task_store.updated_between(
            db, w, midnight(day), midnight(day + timedelta(days=1))
        ).fetchall()
        if not rows:
            return (
                None,
                f"当前项目没有最后更新于{dated[1]}的活跃任务。可发送“任务列表”查看其他任务。",
            )
        if len(rows) > 1:
            options = "\n".join(f"{key[:12]} {name[:24]}" for key, name in rows[:5])
            more = "\n更多任务请查任务列表。" if len(rows) > 5 else ""
            return (
                None,
                f"有多个任务最后更新于{dated[1]}，请用“恢复任务 编号”选择。\n{options}{more}",
            )
        task_store.bind(db, s, rows[0][0])
        return rows[0][0], None
    if OPEN_TASKS.fullmatch(p):
        return None, task_choices(db, w)
    listing = re.fullmatch(r"(任务列表|归档列表)(?: +([1-9][0-9]{0,4}))?", first)
    if listing and p == first:
        return None, task_choices(
            db, w, page=int(listing[2] or 1), archived=listing[1] == "归档列表"
        )
    change = re.fullmatch(r"(归档任务|重开任务) +([a-fA-F0-9]{8,24})", p)
    if change:
        archive = change[1] == "归档任务"
        ids = task_store.matching(db, w, change[2] + "%").fetchall()
        if len(ids) != 1:
            return None, "任务编号不存在或不唯一。"
        task = ids[0][0]
        task_store.set_archived(db, w, task, archive, time.time_ns())
        if archive:
            task_store.unbind(db, task)
        return None, ("已归档 " if archive else "已重开，请恢复任务 ") + task[:12]
    pick = PICK.fullmatch(first)
    named = re.fullmatch(r"(?:恢复|继续)任务[：:] *(.+)", first)
    if (
        not named
        and not pick
        and first == p
        and not re.fullmatch(r"请?(?:继续|恢复|接着)(?:上次|之前|当前)?的?任务。?", p)
    ):
        named = re.fullmatch(
            r"(?:请)?(?:继续|恢复|接着)(?:上次的|上次那个)?([^：:\n]{1,40}?)的?任务[。]?", p
        )
    if first.startswith(("任务列表", "归档列表", "归档任务", "重开任务")):
        return None, "任务命令格式有误。请单独输入列表和页码，或任务操作和编号。"
    if (
        not named
        and not pick
        and first.startswith(("恢复任务", "继续任务"))
        and first not in ("恢复任务", "继续任务")
    ):
        return None, "任务格式有误。请用“恢复任务 编号”或“继续任务：名称”。"
    title = None
    if named:
        ids = task_store.by_title(db, w, named[1].strip()).fetchall()
        if len(ids) != 1:
            return None, task_choices(db, w, named[1].strip())
        task = ids[0][0]
    elif pick:
        ids = task_store.active_matching(db, w, pick[1] + "%").fetchall()
        if len(ids) != 1:
            return None, "任务编号不存在或不唯一。"
        task = ids[0][0]
    elif re.search(r"^新建任务", p):
        title = first[4:].lstrip(" ：:").strip() or None
        if title and len(title) > 40:
            return None, "任务名最多 40 字。"
        task = uuid.uuid4().hex
    elif link:
        return link[0], None
    elif task_store.active(db, w, s).fetchone():
        task = s
    elif writing and not re.match(r"^(恢复|继续|接着)", p):
        task = uuid.uuid4().hex
    else:
        ids = task_store.candidates(db, w).fetchall()
        if len(ids) > 1:
            return None, task_choices(db, w)
        if not ids and not writing:
            return None, None
        task = ids[0][0] if ids else uuid.uuid4().hex
    task_store.ensure(db, w, task)
    if title:
        task_store.set_title(db, w, task, title)
    task_store.bind(db, s, task)
    return task, None


def task_lines(db: sqlite3.Connection, w: str, task: str) -> Iterator[str]:
    row = task_store.title(db, w, task).fetchone()
    if row and row[0]:
        yield "任务名：" + row[0]
    for kind in ("下一步", "进度", "约束", "决策", "待办"):
        for i, b in task_store.notes(db, w, task, kind):
            yield f"{kind}#{i} {b}"
            if kind in ("进度", "下一步"):
                break
