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


def test_busy_db_times_out_without_partial_output(workspace, monkeypatch, tmp_path_factory):
    from workkit_app.infrastructure import snapshots

    monkeypatch.setattr(snapshots, "BUSY_SECONDS", 0.01)
    parent = tmp_path_factory.mktemp("busy")
    with closing(sqlite3.connect(workspace / "state.sqlite")) as writer:
        writer.execute("create table demo(value)")
        writer.execute("begin exclusive")
        with pytest.raises((TimeoutError, sqlite3.OperationalError)):
            backup(workspace, parent / "copy")
    assert not list(parent.iterdir())


def test_partial_output_cleanup_and_retry(workspace, db, tmp_path_factory, monkeypatch):
    from workkit_app.infrastructure import snapshots

    parent = tmp_path_factory.mktemp("full")
    target = parent / "copy"
    original = snapshots.shutil.copyfileobj

    def no_links(*a, **kw):
        raise OSError("unsupported")

    def full(src, out, *args, **kwargs):
        if str(out.name).endswith("manifest.json"):
            raise OSError("full")
        return original(src, out, *args, **kwargs)

    monkeypatch.setattr(snapshots.os, "link", no_links)
    with monkeypatch.context() as m:
        m.setattr(snapshots.shutil, "copyfileobj", full)
        with pytest.raises(OSError, match="full"):
            backup(workspace, target)
    assert not list(parent.iterdir())
    assert backup(workspace, target) == verify_backup(target)


def test_publication_preserves_unrelated_files(tmp_path, monkeypatch):
    from workkit_app.infrastructure import snapshots

    target = tmp_path / "out"
    (tmp_path / "sample").write_bytes(b"sample")

    def concurrent_writer(src, dest):
        dest.write_bytes(b"other")
        raise FileExistsError

    monkeypatch.setattr(snapshots.os, "link", concurrent_writer)
    with pytest.raises(FileExistsError):
        snapshots.publish(tmp_path, target, ["sample"])
    assert (target / "sample").read_bytes() == b"other"


def test_daily_backup_does_not_remove_or_replace(db, workspace, tmp_path_factory):
    from workkit_app.infrastructure.snapshots import daily_backup

    parent = tmp_path_factory.mktemp("daily")
    initial = daily_backup(workspace, parent)
    assert initial["created"]
    old = parent / (initial["folder"][:-10] + "2001-01-01")
    backup(workspace, old)
    (parent / "workkit-2001-01-02").mkdir()
    first = daily_backup(workspace, parent)
    assert not first["created"] and first["verified"] and first["review"] == [old.name]
    assert old.is_dir() and not daily_backup(workspace, parent)["created"]
    manifest = parent / first["folder"] / "manifest.json"
    manifest.write_text("invalid")
    with pytest.raises(ValueError):
        daily_backup(workspace, parent)
    assert manifest.read_text() == "invalid"


def test_daily_backup_separates_workspaces(db, workspace, tmp_path_factory):
    from workkit_app.infrastructure.database import connect
    from workkit_app.infrastructure.snapshots import daily_backup

    parent = tmp_path_factory.mktemp("daily-shared")
    other = tmp_path_factory.mktemp("second")
    first = daily_backup(workspace, parent)
    with closing(connect(other)):
        second = daily_backup(other, parent)
    assert second["created"] and second["folder"] != first["folder"]
