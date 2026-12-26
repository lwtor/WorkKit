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
