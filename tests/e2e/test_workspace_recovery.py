"""Exercise legacy and current workspaces via the standalone CLI."""

import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing

from workkit_app.infrastructure.migrations import MIGRATIONS
from workkit_app.paths import ROOT as root


def test_cli_workspace_recovery(tmp_path):
    latest = len(MIGRATIONS)
    parent = tmp_path
    home = parent / "synthetic workspace"
    home.mkdir()
    env = dict(os.environ, WORKKIT_HOME=str(home), CODEX_HOME=str(parent / "codex"), PYTHONUTF8="1")

    def cli(*args):
        return subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(root / "kit.py"), *args],
            env=env,
            cwd=parent,
            capture_output=True,
            check=True,
            encoding="utf-8",
        ).stdout

    def run(*args):
        return json.loads(cli(*args))

    with closing(sqlite3.connect(home / "state.sqlite")) as db:
        db.executescript((root / "tests/fixtures/workspace-4c56a6f.sql").read_text(encoding="utf8"))
        assert db.execute("pragma user_version").fetchone()[0] == 0
    old = parent / "old copy"
    assert not run("backup-plan", old)["blockers"]
    run("backup", old)
    schema = run("rehearse", old, "--check-only")["schema"]
    assert schema == dict(original=0, current=latest)
    flow = run("flow", "start", root / "examples/release.json")
    key = flow["id"]
    run("flow", "fail", key, "0", "simulated")
    assert run("flow", "search", key[:12], "--state", "failed")["rows"][0]["id"] == key
    run("flow", "resume", key, "1", "recovered")
    assert run("flow", "show", key)["revision"] == 2
    folder = parent / "sample"
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nname: sample\ndescription: example\n---\nExample")
    for note in ("first", "second"):
        (folder / "notes.txt").write_text(note)
        run("package", "import", folder)
    current = parent / "current copy"
    backup = run("backup", current)
    assert backup == run("verify-backup", current)
    report = run("rehearse", current, parent / "restore")
    assert report["counts"]["package_versions"] == 2 and report["schema"] == dict(
        original=latest, current=latest
    )
    with closing(sqlite3.connect(parent / "restore/packages.sqlite")) as packages:
        rows = packages.execute("select body from contents where path='notes.txt' order by body")
        assert rows.fetchall() == [(b"first",), (b"second",)]
    with closing(sqlite3.connect(parent / "restore/state.sqlite")) as db:
        assert db.execute("pragma user_version").fetchone()[0] == latest
        assert db.execute("select revision from runs where id=?", (key,)).fetchone() == (2,)
