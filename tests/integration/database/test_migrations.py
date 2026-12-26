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
