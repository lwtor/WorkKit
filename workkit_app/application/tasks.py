"""Task lookup, session binding and ordered notes."""

import json
import re
import time
import uuid

PICK = re.compile(r"恢复任务\s+([0-9a-f]{8,64})", re.I)


def task_choices(db, w, title=None, page=1, archived=False):
    rows = db.execute(
        """select task,coalesce(title,'未命名') from task_index
        where scope=? and archived=? and (? is null or title=?)
        order by updated desc,task limit 6 offset ?""",
        (w, archived, title, title, (page - 1) * 5),
    ).fetchall()
    command = "重开任务" if archived else "恢复任务"
    label = "归档列表" if archived else "任务列表"
    if not rows:
        return "本页没有匹配的任务。"

    def short(name):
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


def resolve(db, w, s, p, writing):
    # P0.1 did not distinguish generated progress from genuine notes.
    # Only import legacy tasks backed by user-authored constraints or todos.
    db.execute(
        """insert or ignore into tasks select distinct scope,sid from events
                where scope=? and kind in ('约束','待办')""",
        (w,),
    )
    link = db.execute(
        "select b.task from bindings b join task_index t on b.task=t.task where b.sid=? and t.scope=? and t.archived=0",
        (s, w),
    ).fetchone()
    first = p.splitlines()[0]
    listing = re.fullmatch(r"(任务列表|归档列表)(?: +([1-9][0-9]{0,4}))?", first)
    if listing and p == first:
        return None, task_choices(
            db, w, page=int(listing[2] or 1), archived=listing[1] == "归档列表"
        )
    change = re.fullmatch(r"(归档任务|重开任务) +([a-fA-F0-9]{8,24})", p)
    if change:
        archive = change[1] == "归档任务"
        ids = db.execute(
            "select task from tasks where scope=? and task like ? limit 2", (w, change[2] + "%")
        ).fetchall()
        if len(ids) != 1:
            return None, "任务编号不存在或不唯一。"
        task = ids[0][0]
        db.execute(
            "insert or replace into task_state values(?,?,?,?)", (w, task, archive, time.time_ns())
        )
        if archive:
            db.execute("delete from bindings where task=?", (task,))
        return None, ("已归档 " if archive else "已重开，请恢复任务 ") + task[:12]
    pick = PICK.fullmatch(first)
    named = re.fullmatch(r"(?:恢复|继续)任务[：:] *(.+)", first)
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
        ids = db.execute(
            "select task from task_index where archived=0 and scope=? and title=? limit 2",
            (w, named[1].strip()),
        ).fetchall()
        if len(ids) != 1:
            return None, task_choices(db, w, named[1].strip())
        task = ids[0][0]
    elif pick:
        ids = db.execute(
            "select task from task_index where archived=0 and scope=? and task like ? limit 2",
            (w, pick[1] + "%"),
        ).fetchall()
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
    elif db.execute(
        "select 1 from task_index where archived=0 and scope=? and task=?", (w, s)
    ).fetchone():
        task = s
    elif writing and not re.match(r"^(恢复|继续|接着)", p):
        task = uuid.uuid4().hex
    else:
        ids = db.execute(
            "select task from task_index where archived=0 and scope=? limit 2", (w,)
        ).fetchall()
        if len(ids) > 1:
            return None, task_choices(db, w)
        if not ids and not writing:
            return None, None
        task = ids[0][0] if ids else uuid.uuid4().hex
    db.execute("insert or ignore into tasks values(?,?)", (w, task))
    if title:
        db.execute("insert into task_info values(?,?,?)", (w, task, title))
    db.execute("insert or replace into bindings values(?,?)", (s, task))
    return task, None


def task_lines(db, w, task):
    row = db.execute("select title from task_info where scope=? and task=?", (w, task)).fetchone()
    if row and row[0]:
        yield "任务名：" + row[0]
    for kind in ("下一步", "进度", "约束", "决策", "待办"):
        for i, b in db.execute(
            "select id,body from ordered_notes where scope=? and sid=? and kind=? order by activity desc,id desc",
            (w, task, kind),
        ):
            yield f"{kind}#{i} {b}"
            if kind in ("进度", "下一步"):
                break
