import sqlite3
from contextlib import closing

import pytest

from workkit_app.application.packages import import_folder, load
from workkit_app.infrastructure.catalog import catalog
from workkit_app.infrastructure.snapshots import backup, rehearse, verify_backup


@pytest.fixture
def revisions(db, workspace):
    root = workspace / "demo"
    root.mkdir()
    (root / "SKILL.md").write_text("---\nname: demo\ndescription: example\n---\n[doc](doc.txt)")
    versions = []
    with catalog() as packages:
        for value in ("one", "two"):
            (root / "doc.txt").write_text(value)
            versions.append(import_folder(packages, root)["revision"])
        packages.execute(
            "insert into deployments values('target','demo',?,?)", tuple(reversed(versions))
        )
    return versions


def test_all_revisions_recover(workspace, tmp_path_factory, revisions):
    parent = tmp_path_factory.mktemp("recovery")
    doc = backup(workspace, parent / "copy")
    assert verify_backup(parent / "copy") == doc and "packages.sqlite" in doc["files"]
    result = rehearse(parent / "copy", parent / "restore", workspace)
    assert result["counts"]["package_versions"] == 2
    assert result["counts"]["package_deployments"] == 1
    with closing(sqlite3.connect(parent / "restore/packages.sqlite")) as db:
        assert [load(db, "demo", rev).files["doc.txt"] for rev in revisions] == [b"one", b"two"]


@pytest.mark.parametrize(
    "corrupt",
    [
        "update deployments set previous='bad'",
        "delete from versions",
        "update contents set body=x'01'",
    ],
)
def test_reject_damaged_catalog(workspace, tmp_path_factory, revisions, corrupt):
    parent = tmp_path_factory.mktemp("damaged")
    with catalog() as db:
        db.execute(corrupt)
    backup(workspace, parent / "copy")
    with pytest.raises(ValueError):
        rehearse(parent / "copy", parent / "restore", workspace)
    assert not (parent / "restore").exists()


def test_backup_plan_is_read_only(workspace, tmp_path_factory):
    from workkit_app.infrastructure.snapshots import backup_plan

    missing = workspace / "missing"
    assert backup_plan(missing)["blockers"] == ["not-a-file:state.sqlite"]
    assert not missing.exists()
    dest = tmp_path_factory.mktemp("dest") / "copy"
    with closing(sqlite3.connect(workspace / "state.sqlite")) as db:
        db.execute("pragma journal_mode=wal")
        db.execute("create table private_data(body)")
        db.execute("insert into private_data values('private note')")
        db.commit()
        report = backup_plan(workspace, dest)
        assert report["files"][0]["wal"] > 0 and not report["blockers"]
        assert str(workspace) not in str(report) and "private note" not in str(report)
        assert not dest.exists()
        assert "inside-workspace" in backup_plan(workspace, workspace / "copy")["blockers"]
        assert "destination-exists" in backup_plan(workspace, dest.parent)["blockers"]


def test_rehearsal_migrates_only_disposable_copy(workspace, tmp_path_factory):
    from workkit_app.infrastructure.migrations import MIGRATIONS, migrate

    parent = tmp_path_factory.mktemp("old")
    with closing(sqlite3.connect(workspace / "state.sqlite")) as db:
        migrate(db, MIGRATIONS[:1])
        with db:
            db.execute("insert into events values(1,'here','policy','pref','private note')")
    doc = backup(workspace, parent / "copy")
    result = rehearse(parent / "copy", None, workspace)
    assert result["check_only"] and result["schema"] == dict(original=1, current=len(MIGRATIONS))
    assert "private note" not in str(result)
    assert doc == verify_backup(parent / "copy")
    rehearse(parent / "copy", parent / "restore", workspace)
    for root in [workspace, parent / "restore"]:
        with closing(sqlite3.connect(root / "state.sqlite")) as db:
            assert db.execute("pragma user_version").fetchone() == (1,)


def test_newer_schema_rejected(db, workspace, tmp_path_factory):
    db.execute("pragma user_version=999")
    parent = tmp_path_factory.mktemp("future")
    backup(workspace, parent / "copy")
    with pytest.raises(ValueError, match="Unsupported"):
        rehearse(parent / "copy", parent / "restore", workspace)
    assert not (parent / "restore").exists()
