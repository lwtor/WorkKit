"""SQLite procedure queries. The calling use case owns the transaction."""

import sqlite3


def create(db: sqlite3.Connection, key: str, spec: str, updated: int) -> sqlite3.Cursor:
    return db.execute(
        "insert into runs values(?,?,'active',0,0,?)",
        (key, spec, updated),
    )


def append_log(
    db: sqlite3.Connection,
    key: str,
    revision: int,
    position: int,
    action: str,
    note: str,
    stamp: int,
) -> sqlite3.Cursor:
    return db.execute(
        "insert into run_log values(?,?,?,?,?,?)",
        (key, revision, position, action, note, stamp),
    )


def advance(
    db: sqlite3.Connection, state: str, position: int, revision: int, stamp: int, key: str
) -> sqlite3.Cursor:
    return db.execute(
        "update runs set state=?,position=?,revision=?,updated=? where id=?",
        (state, position, revision, stamp, key),
    )


def by_states(db: sqlite3.Connection, states: tuple[str, str]) -> sqlite3.Cursor:
    return db.execute(
        """select id from runs where state in (?,?)
                order by updated desc,rowid desc limit 15""",
        states,
    )


def get(db: sqlite3.Connection, key: str) -> sqlite3.Cursor:
    return db.execute("select spec,state,position,revision,updated from runs where id=?", (key,))


def spec(db: sqlite3.Connection, key: str) -> sqlite3.Cursor:
    return db.execute("select spec from runs where id=?", (key,))


def recent(db: sqlite3.Connection) -> sqlite3.Cursor:
    return db.execute("select id from runs order by updated desc,rowid desc limit 30")


def insights(db: sqlite3.Connection, offset: int) -> sqlite3.Cursor:
    return db.execute(
        """with grouped as (
            select flow_identity(spec) code,state,updated,id from runs
        ), summaries as (
            select code,count(*) total,sum(state='completed') finished,sum(state='cancelled') cancelled,
                   sum(state='waiting') waiting,sum(state='active') active,max(updated) last,min(id) sample
            from grouped group by code order by last desc,code limit 11 offset ?
        ), pauses as (
            select g.code,l.position,count(*) times,count(distinct l.run) affected,
                sum(l.action='fail') failures,
                sum(case when l.action='fail' and successor.action='resume' then 1 else 0 end) retries
            from grouped g join summaries s on s.code=g.code
            join run_log l on l.run=g.id and l.action in ('wait','fail')
            left join run_log successor on successor.run=l.run and successor.revision=l.revision+1
            group by g.code,l.position
        )
        select s.code,s.total,s.finished,s.cancelled,s.waiting,s.active,s.last,s.sample,
               p.position,p.times,p.affected,p.failures,p.retries from summaries s left join pauses p on p.code=s.code
        order by s.last desc,s.code,p.times desc,p.position""",
        (offset,),
    )


def history(db: sqlite3.Connection, key: str, revision: int) -> sqlite3.Cursor:
    return db.execute(
        "select revision,position,action,note,stamp from run_log where run=? and revision<=? order by revision",
        (key, revision),
    )


def output(db: sqlite3.Connection, key: str, position: int, revision: int) -> sqlite3.Cursor:
    return db.execute(
        """select note from run_log where run=? and position=?
            and action='done' and revision<=? limit 2""",
        (key, position, revision),
    )


def last_note(db: sqlite3.Connection, key: str, revision: int) -> sqlite3.Cursor:
    return db.execute(
        "select substr(note,1,180) from run_log where run=? and revision=?",
        (key, revision),
    )


def latest_events(db: sqlite3.Connection, key: str, before: int) -> sqlite3.Cursor:
    return db.execute(
        """select position,action,note,stamp,revision from run_log
                 where run=? and revision<? order by revision desc limit 21""",
        (key, before),
    )


def setup(db: sqlite3.Connection) -> None:
    db.execute("""create table if not exists runs(
        id text primary key, spec text not null, state text not null,
        position integer not null, revision integer not null, updated integer not null)""")
    db.execute("""create table if not exists run_log(
        run text, revision integer, position integer, action text, note text,
        stamp integer, primary key(run,revision))""")
    db.execute("create index if not exists by_updated on runs(updated desc)")


def search(
    db: sqlite3.Connection, query: str, state: str, offset: int, day: str | None = None
) -> sqlite3.Cursor:
    return db.execute(
        """select r.id,r.spec,r.state,r.position,r.revision,r.updated,
        coalesce(l.action,'') from runs r
        left join run_log l on l.run=r.id and l.revision=r.revision
        where (?='' or r.state=? or (?='failed' and r.state='waiting' and l.action='fail'))
        and (? is null or date(r.updated,'unixepoch','localtime')=?)
        and (?='' or instr(r.id,?)=1 or instr(flow_name(r.spec),?)>0)
        order by r.updated desc,r.rowid desc limit 16 offset ?""",
        (state, state, state, day, day, query, query, query, offset),
    )
