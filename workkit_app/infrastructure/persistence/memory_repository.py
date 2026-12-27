"""SQLite memory queries. The calling use case owns the transaction."""

import re
import sqlite3
import unicodedata


def clear_terms(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("delete from terms where ref=?", (ref,))


def remove(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("delete from events where id=?", (ref,))


def edit(db: sqlite3.Connection, body: str, ref: int) -> sqlite3.Cursor:
    return db.execute(
        "update events set body=? where id=?",
        (body, ref),
    )


def revision(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute(
        """select scope,sid,kind,body,exists(select 1 from muted_prefs where ref=events.id)
                      from events where id=?""",
        (ref,),
    )


def event(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("select scope,kind,body from events where id=?", (ref,))


def add_terms(db: sqlite3.Connection, entries: list[tuple[str, str, int]]) -> sqlite3.Cursor:
    return db.executemany("insert into terms values(?,?,?)", entries)


def mute(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("insert or ignore into muted_prefs values(?)", (ref,))


def unmute(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("delete from muted_prefs where ref=?", (ref,))


def sources(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute(
        "select source from pref_sources where pref=? order by source desc limit 20", (ref,)
    )


def has_policy(db: sqlite3.Connection, scope: str, body: str) -> sqlite3.Cursor:
    return db.execute(
        "select 1 from events where scope=? and sid='policy' and kind='pref' and body=?",
        (scope, body),
    )


def muted(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("select 1 from muted_prefs where ref=?", (ref,))


def project(db: sqlite3.Connection, scope: str) -> sqlite3.Cursor:
    return db.execute("select 1 from projects where scope=?", (scope,))


def save(db: sqlite3.Connection, scope: str, session: str, kind: str, body: str) -> sqlite3.Cursor:
    return db.execute(
        "insert or ignore into events(scope,sid,kind,body) values(?,?,?,?)",
        (scope, session, kind, body),
    )


def record_activity(
    db: sqlite3.Connection, scope: str, session: str, kind: str, body: str
) -> sqlite3.Cursor:
    return db.execute(
        """insert or replace into task_activity(ref)
            select id from events where scope=? and sid=? and kind=? and body=?""",
        (scope, session, kind, body),
    )


def matching(db: sqlite3.Connection, scope: str, word: str) -> sqlite3.Cursor:
    return db.execute(
        """select t.ref,e.body,e.scope from terms t join events e on e.id=t.ref and e.scope=t.scope
        where e.kind='pref' and t.scope=? and t.word=? and t.ref not in (select hidden from inactive_prefs)
        order by t.ref desc limit 32""",
        (scope, word),
    )


def short_candidates(db: sqlite3.Connection, scope: str, word: str) -> sqlite3.Cursor:
    # Older workspaces never indexed two-letter words.
    return db.execute(
        """select id,body,scope from events where scope=? and kind='pref'
        and instr(lower(body),?) and id not in (select hidden from inactive_prefs)
        order by id desc limit 32""",
        (scope, word),
    )


def overridden(db: sqlite3.Connection, scope: str, body: str) -> bool:
    return (
        db.execute(
            """select 1 from events where scope=? and body=? and kind='pref'
        and id not in (select hidden from inactive_prefs) limit 1""",
            (scope, body),
        ).fetchone()
        is not None
    )


def latest(db: sqlite3.Connection, scope: str) -> sqlite3.Cursor:
    return db.execute(
        "select id,body from events where scope=? and kind='pref' and id not in (select hidden from inactive_prefs) order by id desc limit 3",
        (scope,),
    )


def injected(db: sqlite3.Connection, refs: set[int], now: int) -> None:
    db.executemany(
        "update preference_usage set hits=hits+1,last_used=? where ref=?",
        [(now, ref) for ref in refs],
    )


def usage(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("select since,hits,last_used from preference_usage where ref=?", (ref,))


def search(
    db: sqlite3.Connection, query: str, scope: str, category: str, page: int, limit: int
) -> tuple[sqlite3.Cursor, int, int]:
    conditions: list[str] = []
    values: list[str] = []
    if category in ("偏好", "任务"):
        conditions.append(
            "kind='pref'" if category == "偏好" else "kind not in ('pref','项目知识')"
        )
    elif category in ("项目知识", "进度", "下一步", "约束", "决策", "待办"):
        conditions.append("kind=?")
        values.append(category)
    elif category == "已暂停":
        conditions.append("kind='pref' and id in (select ref from muted_prefs)")
    elif category == "长期未注入":
        conditions.append("""id in (select ref from preference_usage where
            coalesce(last_used,since)<=cast(strftime('%s','now') as integer)-90*86400)
            and id not in (select hidden from inactive_prefs)""")
    if scope:
        conditions.append("instr(scope,?)=1")
        values.append("global" if scope == "全局" else scope.lower())
    if query:
        conditions.append("(instr(lower(body),lower(?)) or instr(kind,?))")
        values.extend([query, query])
    where = " where " + " and ".join(conditions) if conditions else ""
    total = int(db.execute("select count(*) from events" + where, values).fetchone()[0])
    page = min(page, max(1, (total + limit - 1) // limit))
    sql = "select id,kind,scope,body from events" + where + " order by id desc limit ? offset ?"
    return db.execute(sql, [*values, limit, (page - 1) * limit]), total, page


def history(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute(
        "select saved,body from preference_history where ref=? order by seq desc limit 5", (ref,)
    )


def snapshot(db: sqlite3.Connection, ref: int, body: str, now: int) -> None:
    db.execute("insert into preference_history(ref,body,saved) values(?,?,?)", (ref, body, now))
    db.execute(
        """delete from preference_history where ref=? and seq not in
        (select seq from preference_history where ref=? order by seq desc limit 5)""",
        (ref, ref),
    )


def clear_history(db: sqlite3.Connection, ref: int) -> None:
    db.execute("delete from preference_history where ref=?", (ref,))


def opposite_ids(db: sqlite3.Connection, scope: str, body: str) -> sqlite3.Cursor:
    return db.execute(
        """select id from events where scope in (?, 'global') and kind='pref'
        and body=? and id not in (select hidden from inactive_prefs) order by id desc limit 5""",
        (scope, body),
    )


def pin_knowledge(db: sqlite3.Connection, ref: int) -> None:
    """A human edit takes precedence over future automatic updates."""
    db.execute(
        "update events set sid=replace(sid,'auto:','manual:') where id=? and kind='项目知识' and sid like 'auto:%'",
        (ref,),
    )


def upsert_fact(db: sqlite3.Connection, scope: str, field: str, value: str) -> None:
    body = f"{field}：{value}"

    def normalized(text: str) -> str:
        return re.sub(r"[\s。！!]+", "", unicodedata.normalize("NFKC", text)).casefold()

    auto = "auto:" + field
    for existing, source in db.execute(
        "select body,sid from events where scope=? and kind='项目知识'", (scope,)
    ):
        if normalized(existing) == normalized(body):
            return
        if source.startswith(("manual:", "auto:")) and normalized(
            source.split(":", 1)[1]
        ) == normalized(field):
            field = source.split(":", 1)[1]
            auto = "auto:" + field
            body = field + "：" + value
            break
    prior = db.execute(
        "select id,body,sid from events where scope=? and kind='项目知识' and sid in (?,?)",
        (scope, auto, "manual:" + field),
    ).fetchone()
    if (
        prior
        and db.execute(
            "select 1 from knowledge_status where ref=? and active=0", (prior[0],)
        ).fetchone()
    ):
        return
    if prior and (prior[2] != auto or prior[1] == body or prior[1].startswith(body + "（")):
        return
    if db.execute(
        "select 1 from events where scope=? and kind='项目知识' and sid='knowledge' and (body=? or instr(body,?)=1)",
        (scope, body, field + "："),
    ).fetchone():
        return
    if prior:
        db.execute("update events set body=? where id=?", (body, prior[0]))
    else:
        db.execute(
            "insert into events(scope,sid,kind,body) values(?,?,'项目知识',?)",
            (scope, auto, body),
        )
