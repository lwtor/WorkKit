import sqlite3
from contextlib import closing

import pytest

from workkit_app import VERSION
from workkit_app.infrastructure import installer
from workkit_app.infrastructure.migrations import MIGRATIONS


@pytest.fixture
def root(workspace, monkeypatch):
    monkeypatch.delenv("WORKKIT_HOME", raising=False)
    monkeypatch.setattr(installer, "ROOT", workspace)
    monkeypatch.setattr(installer, "RUN", workspace / "runtime")
    monkeypatch.setattr(installer.shutil, "which", lambda _: "mock-gh")
    return workspace


def plans():
    return [installer.local_plan(True), installer.full_plan("join", True)]


def test_no_install_downgrade(root):
    init = root / "runtime/workkit_app/__init__.py"
    init.parent.mkdir(parents=True)
    init.write_text('VERSION = "99.0.0"')
    for report in plans():
        assert report["installed"] == "99.0.0" and report["target"] == VERSION
        assert any("downgrade" in b for b in report["blockers"])
    with pytest.raises(SystemExit, match="downgrade"):
        installer.install_local(True)
    assert init.read_text() == 'VERSION = "99.0.0"'


@pytest.mark.parametrize("schema", [0, 1, len(MIGRATIONS), 999])
def test_schema_preflight_read_only(root, schema):
    path = root / "state.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute(f"pragma user_version={schema}")
    before = path.read_bytes()
    for report in plans():
        assert report["schema"] == schema
        assert report["migration_pending"] == (schema < len(MIGRATIONS))
        assert bool(report["blockers"]) == (schema == 999)
    assert path.read_bytes() == before and not (root / "runtime").exists()
