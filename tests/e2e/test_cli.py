import subprocess
import sys

from workkit_app import VERSION
from workkit_app.paths import ROOT


def test_cli_without_site_packages(workspace):
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(ROOT / "kit.py"), "--version"],
        cwd=workspace,
        capture_output=True,
        check=True,
    )
    assert result.stdout.strip() == f"WorkKit {VERSION}".encode()
    assert not (workspace / "state.sqlite").exists()


def test_backup_plan_cli(workspace, db):
    import json

    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            str(ROOT / "kit.py"),
            "backup-plan",
            str(workspace / "invalid"),
        ],
        cwd=workspace,
        capture_output=True,
    )
    assert result.returncode == 1
    assert "inside-workspace" in json.loads(result.stdout)["blockers"]
    assert not (workspace / "invalid").exists()


def test_rehearsal_cli(workspace, db, tmp_path_factory):
    import json

    from workkit_app.infrastructure.snapshots import backup

    folder = tmp_path_factory.mktemp("cli") / "backup"
    backup(workspace, folder)
    cmd = [sys.executable, "-I", "-S", "-B", str(ROOT / "kit.py"), "rehearse", str(folder)]
    result = subprocess.run([*cmd, "--check-only"], capture_output=True, check=True)
    assert json.loads(result.stdout)["check_only"]
    assert subprocess.run(cmd, capture_output=True).returncode == 2
    assert (
        subprocess.run(
            [*cmd, str(folder.parent / "copy"), "--check-only"], capture_output=True
        ).returncode
        == 2
    )
