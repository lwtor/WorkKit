"""SQLite memory queries. The calling use case owns the transaction."""

import sqlite3


def clear_terms(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("delete from terms where ref=?", (ref,))


def remove(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("delete from events where id=?", (ref,))


def edit(db: sqlite3.Connection, body: str, ref: int) -> sqlite3.Cursor:
    return db.execute(
        "update events set body=? where id=?",
        (
            body,
            ref,
        ),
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
        (
            scope,
            body,
        ),
    )


def muted(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("select 1 from muted_prefs where ref=?", (ref,))


def project(db: sqlite3.Connection, scope: str) -> sqlite3.Cursor:
    return db.execute("select 1 from projects where scope=?", (scope,))


def save(db: sqlite3.Connection, scope: str, session: str, kind: str, body: str) -> sqlite3.Cursor:
    return db.execute(
        "insert or ignore into events(scope,sid,kind,body) values(?,?,?,?)",
        (
            scope,
            session,
            kind,
            body,
        ),
    )


def record_activity(
    db: sqlite3.Connection, scope: str, session: str, kind: str, body: str
) -> sqlite3.Cursor:
    return db.execute(
        """insert or replace into task_activity(ref)
            select id from events where scope=? and sid=? and kind=? and body=?""",
        (
            scope,
            session,
            kind,
            body,
        ),
    )


def matching(db: sqlite3.Connection, scope: str, word: str) -> sqlite3.Cursor:
    return db.execute(
        "select ref from terms where scope in (?, 'global') and word=? and ref not in (select hidden from inactive_prefs) order by ref desc limit 8",
        (
            scope,
            word,
        ),
    )


def content(db: sqlite3.Connection, ref: int) -> sqlite3.Cursor:
    return db.execute("select body,scope from events where id=?", (ref,))


def latest(db: sqlite3.Connection, scope: str) -> sqlite3.Cursor:
    return db.execute(
        "select id,body from events where scope=? and kind='pref' and id not in (select hidden from inactive_prefs) order by id desc limit 3",
        (scope,),
    )


def search(
    db: sqlite3.Connection, query: str, scope: str, category: str, page: int, limit: int
) -> tuple[sqlite3.Cursor, int, int]:
    conditions: list[str] = []
    values: list[str] = []
    if category in ("偏好", "任务"):
        conditions.append("kind='pref'" if category == "偏好" else "kind!='pref'")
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
