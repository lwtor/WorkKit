"""SQLite task queries. The calling use case owns the transaction."""

import sqlite3


def import_legacy(db: sqlite3.Connection, scope: str) -> sqlite3.Cursor:
    return db.execute(
        """insert or ignore into tasks select distinct scope,sid from events
                where scope=? and kind in ('约束','待办')""",
        (scope,),
    )


def ensure(db: sqlite3.Connection, scope: str, task: str) -> sqlite3.Cursor:
    return db.execute(
        "insert or ignore into tasks values(?,?)",
        (scope, task),
    )


def bind(db: sqlite3.Connection, session: str, task: str) -> sqlite3.Cursor:
    return db.execute(
        "insert or replace into bindings values(?,?)",
        (session, task),
    )


def set_archived(
    db: sqlite3.Connection, scope: str, task: str, archived: bool, updated: int
) -> sqlite3.Cursor:
    return db.execute(
        "insert or replace into task_state values(?,?,?,?)",
        (scope, task, archived, updated),
    )


def set_title(db: sqlite3.Connection, scope: str, task: str, title: str) -> sqlite3.Cursor:
    return db.execute(
        "insert into task_info values(?,?,?)",
        (scope, task, title),
    )


def notes(db: sqlite3.Connection, scope: str, task: str, kind: str) -> sqlite3.Cursor:
    return db.execute(
        "select id,body from ordered_notes where scope=? and sid=? and kind=? order by activity desc,id desc",
        (scope, task, kind),
    )


def choices(
    db: sqlite3.Connection, scope: str, archived: bool, title: str | None, offset: int
) -> sqlite3.Cursor:
    return db.execute(
        """select task,coalesce(title,'未命名') from task_index
        where scope=? and archived=? and (? is null or title=?)
        order by updated desc,task limit 6 offset ?""",
        (scope, archived, title, title, offset),
    )


def bound(db: sqlite3.Connection, session: str, scope: str) -> sqlite3.Cursor:
    return db.execute(
        "select b.task from bindings b join task_index t on b.task=t.task where b.sid=? and t.scope=? and t.archived=0",
        (session, scope),
    )


def unbind(db: sqlite3.Connection, task: str) -> sqlite3.Cursor:
    return db.execute("delete from bindings where task=?", (task,))


def title(db: sqlite3.Connection, scope: str, task: str) -> sqlite3.Cursor:
    return db.execute(
        "select title from task_info where scope=? and task=?",
        (scope, task),
    )


def matching(db: sqlite3.Connection, scope: str, prefix: str) -> sqlite3.Cursor:
    return db.execute(
        "select task from tasks where scope=? and task like ? limit 2",
        (scope, prefix),
    )


def by_title(db: sqlite3.Connection, scope: str, title: str) -> sqlite3.Cursor:
    return db.execute(
        "select task from task_index where archived=0 and scope=? and title=? limit 2",
        (scope, title),
    )


def active_matching(db: sqlite3.Connection, scope: str, prefix: str) -> sqlite3.Cursor:
    return db.execute(
        "select task from task_index where archived=0 and scope=? and task like ? limit 2",
        (scope, prefix),
    )


def active(db: sqlite3.Connection, scope: str, task: str) -> sqlite3.Cursor:
    return db.execute(
        "select 1 from task_index where archived=0 and scope=? and task=?",
        (scope, task),
    )


def candidates(db: sqlite3.Connection, scope: str) -> sqlite3.Cursor:
    return db.execute("select task from task_index where archived=0 and scope=? limit 2", (scope,))


def search(
    db: sqlite3.Connection, mode: str, archived: bool, term: str, offset: int, scope: str = ""
) -> sqlite3.Cursor:
    return db.execute(
        """select t.scope,t.task,coalesce(t.title,'未命名'),t.archived,t.updated,
           coalesce(p.alias,substr(t.scope,1,8)),
           (select substr(body,1,300) from ordered_notes where scope=t.scope and sid=t.task
            and kind='下一步' order by activity desc,id desc limit 1)
           from task_index t left join projects p on p.scope=t.scope
           where (?='全部' or t.archived=?) and (?='' or t.scope=?) and
           (instr(lower(coalesce(t.title,'未命名')),lower(?))
            or instr(coalesce(p.alias,''),lower(?)) or instr(substr(t.scope,1,8),lower(?))
            or instr(substr(t.task,1,12),lower(?)))
           order by t.updated desc,t.scope,t.task limit 16 offset ?""",
        (mode, archived, scope, scope, term, term, term, term, offset),
    )


def details(db: sqlite3.Connection, scope: str, task: str) -> sqlite3.Cursor:
    return db.execute(
        """select coalesce(title,'未命名'),archived,coalesce(p.alias,substr(t.scope,1,8))
                      from task_index t left join projects p on p.scope=t.scope
                      where t.scope=? and t.task=?""",
        (scope, task),
    )


def page_notes(db: sqlite3.Connection, scope: str, task: str, offset: int) -> sqlite3.Cursor:
    return db.execute(
        """
        select id,kind,substr(body,1,2000),length(body) from ordered_notes
        where scope=? and sid=? and kind in ('下一步','进度','约束','决策','待办')
        order by activity desc,id desc limit 11 offset ?""",
        (scope, task, offset),
    )


def touch(db: sqlite3.Connection, scope: str, task: str, updated: int) -> sqlite3.Cursor:
    return db.execute(
        "insert or replace into task_state values(?,?,0,?)",
        (scope, task, updated),
    )


def updated_between(db: sqlite3.Connection, scope: str, start: int, end: int) -> sqlite3.Cursor:
    return db.execute(
        """select task,coalesce(title,'未命名') from task_index
        where scope=? and archived=0 and updated>=? and updated<?
        order by updated desc,task limit 6""",
        (scope, start, end),
    )


def revision(db: sqlite3.Connection, scope: str, task: str) -> str | None:
    row = db.execute(
        """select t.updated,t.archived,count(n.id),coalesce(max(n.activity),0)
        from task_index t left join ordered_notes n on t.scope=n.scope and t.task=n.sid
        where t.scope=? and t.task=? group by t.scope,t.task""",
        (scope, task),
    ).fetchone()
    return ":".join(map(str, row)) if row else None
