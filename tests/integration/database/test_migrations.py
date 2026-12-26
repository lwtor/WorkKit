import sqlite3
from contextlib import closing

import pytest

from workkit_app.infrastructure.database import connect
from workkit_app.infrastructure.migrations import MIGRATIONS, migrate, version


def test_legacy_reopen(workspace):
    with closing(sqlite3.connect(workspace / "state.sqlite")) as old:
        old.execute("create table tasks(scope text, task text,primary key(scope,task))")
        old.execute("insert into tasks values('p','kept')")
        old.commit()
    for _ in range(2):
        with closing(connect(workspace)) as db:
            assert version(db) == len(MIGRATIONS)
            assert db.execute("select task from task_index").fetchall() == [("kept",)]


def test_failed_upgrade_is_atomic(db):
    with pytest.raises(sqlite3.OperationalError):
        migrate(db, (*MIGRATIONS, "create table partial(id);", "insert into missing values(1);"))
    assert version(db) == len(MIGRATIONS)
    assert not db.execute("select 1 from sqlite_master where name='partial'").fetchone()
    db.execute("pragma user_version=999")
    with pytest.raises(RuntimeError):
        migrate(db)
    assert version(db) == 999


def test_pre_refactor_workspace(workspace):
    """Synthetic data created by the unmodified 4c56a6f code, including its SQLite views."""
    from pathlib import Path

    from workkit_app.application import flows, sessions, tasks

    fixture = Path(__file__).resolve().parents[2] / "fixtures" / "workspace-4c56a6f.sql"
    with closing(sqlite3.connect(workspace / "state.sqlite")) as old:
        old.executescript(fixture.read_text(encoding="utf8"))
        assert version(old) == 0
    with closing(connect(workspace)) as db:
        assert db.execute("select sent from sync_events").fetchall() == [(0,)]
        with db:
            task, _ = tasks.resolve(db, "project", "session", "继续上次任务", False)
            assert any("必须兼容" in text for text in tasks.task_lines(db, "project", task))
            assert sessions.preferences(db, "project", "周报")
        item = flows.recent(db)[0]
        assert item["current"] == "ship"
        assert flows.advance(db, item["id"], 1, "done", "shipped")["state"] == "completed"
    with closing(connect(workspace)) as reopened:
        assert flows.show(reopened, item["id"])["revision"] == 2
        assert reopened.execute("pragma integrity_check").fetchone() == ("ok",)


def test_upgrade_v1_usage():
    with closing(sqlite3.connect(":memory:")) as db:
        migrate(db, MIGRATIONS[:1])
        with db:
            db.execute("insert into events values(1,'global','policy','pref','标题左对齐')")
        migrate(db)
        since, hits, last = db.execute(
            "select since,hits,last_used from preference_usage where ref=1"
        ).fetchone()
        assert since > 0 and hits == 0 and last is None
        assert db.execute("select body from events").fetchone() == ("标题左对齐",)
        assert not db.execute("select * from preference_history").fetchall()
