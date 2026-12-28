"""Exercise an existing database without touching the installed runtime."""

import plistlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from workkit_app.application import sessions as wk
from workkit_app.infrastructure import installer as install
from workkit_app.infrastructure import upgrade


def stage_file(name, base):
    target = base / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(name, target)


def files_in(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


assert set(install.RUNTIME_FILES) == set(upgrade.FILES)
assert plistlib.loads(plistlib.dumps(install.agent()))["StartInterval"] == 120
with tempfile.TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = sqlite3.connect(wk.HOME / "state.sqlite")
    db.executescript("""
        create table events(id integer primary key,scope text,sid text,kind text,body text,unique(scope,sid,kind,body));
        create table tasks(scope text,task text,primary key(scope,task));
        create table bindings(sid text primary key,task text not null);
        insert into events values(1,'old','abcd1234abcd','约束','历史约束');
        insert into tasks values('old','abcd1234abcd');
        insert into bindings values('original','abcd1234abcd');
    """)
    db.close()
    for _ in range(2):
        db = wk.open_db()
        from workkit_app.application.tasks import task_lines

        assert list(task_lines(db, "old", "abcd1234abcd")) == ["约束#1 历史约束"]
        assert db.execute("select archived from task_index").fetchone() == (0,)
        assert db.execute("select * from bindings").fetchone() == ("original", "abcd1234abcd")
        db.close()
    stage = wk.HOME / "runtime"
    stage.mkdir()
    for name in install.RUNTIME_FILES:
        stage_file(name, stage)
    for file, args in (("kit.py", ["--help"]), ("sync.py", ["selftest"])):
        subprocess.run(
            [sys.executable, "-I", "-B", str(stage / file), *args],
            check=True,
            stdout=subprocess.DEVNULL,
        )
print("PASS staged runtime and legacy task schema")

import os
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "Local Data"
    codex = Path(tmp) / "Codex Data"
    with (
        patch.object(install, "ROOT", root),
        patch.object(install, "RUN", root / "runtime"),
        patch.dict(os.environ, {"CODEX_HOME": str(codex)}),
    ):
        os.environ.pop("WORKKIT_HOME", None)
        install.install_local(True)
        assert not codex.exists()
        install.install_local(False)
        hooks = codex / "hooks.json"
        data = hooks.read_bytes()
        install.install_local(False)
        assert hooks.read_bytes() == data
        assert not (install.RUN / "sync.py").exists()
        wk.HOME = root
        db = wk.open_db()
        with db:
            db.execute("insert into sync_config values('vault','fixture')")
        db.close()
        try:
            install.install_local(False)
        except SystemExit:
            pass
        else:
            raise AssertionError("paired database")
print("PASS local-only install")
import json

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "elsewhere"
    codex = Path(tmp) / "codex"
    with (
        patch.object(install, "ROOT", root),
        patch.object(install, "RUN", root / "runtime"),
        patch.dict(os.environ, {"CODEX_HOME": str(codex)}),
    ):
        os.environ.pop("WORKKIT_HOME", None)
        report = install.local_plan()
        assert not report["blockers"] and len(report["files"]) == len(install.LOCAL_FILES)
        assert not root.exists() and not codex.exists()
        codex.mkdir()
        other = dict(hooks=dict(Stop=[dict(hooks=[dict(command="custom workkit.py")])]))
        (codex / "hooks.json").write_text(json.dumps(other))
        assert install.local_plan()["blockers"]
        assert not root.exists()
print("PASS local preflight")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "local"
    codex = Path(tmp) / "codex"
    with (
        patch.object(install, "ROOT", root),
        patch.object(install, "RUN", root / "runtime"),
        patch.dict(os.environ, {"CODEX_HOME": str(codex)}),
    ):
        os.environ.pop("WORKKIT_HOME", None)
        install.disable_local()
        assert not root.exists() and not codex.exists()
        codex.mkdir()
        path = codex / "hooks.json"
        custom = {"hooks": [{"type": "command", "command": "other"}]}
        path.write_text(json.dumps({"hooks": {"Stop": [custom]}}))
        install.install_local(False)
        wk.HOME = root
        db = wk.open_db()
        db.close()
        install.disable_local()
        result = json.loads(path.read_bytes())["hooks"]
        assert result["Stop"] == [custom] and not result["SessionStart"]
        assert (root / "state.sqlite").exists() and (install.RUN / "kit.py").exists()
        files = list(codex.iterdir())
        install.disable_local()
        assert set(files) == set(codex.iterdir())
print("PASS disable preserves third-party hooks")

from workkit_app.infrastructure.hooks import merge

windows = Path(r"C:\Users\Demo User\WorkKit\runtime\workkit.py")
with patch.object(sys, "executable", r"C:\Program Files\Python312\python.exe"):
    sample = merge({}, windows)
    expected = r'"C:\Program Files\Python312\python.exe" -I "C:\Users\Demo User\WorkKit\runtime\workkit.py"'
    assert sample["hooks"]["Stop"][0]["hooks"][0]["command"] == expected
    assert len(merge(sample, windows)["hooks"]["Stop"]) == 1
    assert not merge(sample, windows, True)["hooks"]["Stop"]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "Local"
    codex = Path(tmp) / "Code"
    with (
        patch.object(install, "ROOT", root),
        patch.object(install, "RUN", root / "runtime"),
        patch.dict(os.environ, {"CODEX_HOME": str(codex)}),
    ):
        os.environ.pop("WORKKIT_HOME", None)
        install.install_local(False)
        assert all(v == "unchanged" for v in install.local_plan()["hooks"].values())
        old = install.RUN / "workkit_app/application/flows.py"
        old.write_text("# previous version")
        assert (
            install.local_plan()["files"]["workkit_app/application/flows.py"]
            == "backup-and-replace"
        )
        install.install_local(False)
        assert old.read_bytes() == Path("workkit_app/application/flows.py").read_bytes()
        saved = list(install.RUN.glob("workkit_app/application/flows.bak-*"))
        assert len(saved) == 1 and saved[0].read_text() == "# previous version"
        install.install_local(False)
        assert list(install.RUN.glob("workkit_app/application/flows.bak-*")) == saved
        config = codex / "hooks.json"
        existing = json.loads(config.read_bytes())
        existing["hooks"]["Stop"][0]["hooks"][0]["timeout"] = 17
        config.write_text(json.dumps(existing))
        assert install.local_plan()["blockers"]
        try:
            install.disable_local()
        except SystemExit:
            pass
        else:
            raise AssertionError("custom hook removed")
        assert json.loads(config.read_bytes()) == existing
print("PASS quoted paths, upgrades and customized hook preservation")
with tempfile.TemporaryDirectory() as tmp:
    for name in install.LOCAL_FILES:
        stage_file(name, Path(tmp))
    cli = [sys.executable, "-I", "-S", "-B", str(Path(tmp) / "kit.py")]
    assert (
        subprocess.check_output(cli + ["--version"]).decode().strip()
        == "WorkKit " + upgrade.VERSION
    )
    help_text = subprocess.check_output(cli + ["--help"]).decode("utf8")
    assert "kit.py flow preview" in help_text and "verify-backup" in help_text
    invalid = Path(tmp) / "bad.json"
    invalid.write_text("{")
    error = subprocess.run(cli + ["flow", "preview", str(invalid)], capture_output=True)
    assert error.returncode == 2 and b"JSON" in error.stderr
print("PASS standalone CLI help and version")
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp) / "untouched"
    result = subprocess.check_output(
        [sys.executable, "-I", "-S", "-B", "kit.py", "demo"],
        env=dict(os.environ, WORKKIT_HOME=str(home), CODEX_HOME=str(home)),
    )
    text = result.decode("utf8")
    assert "核对测试结果" in text and "completed" in text and "同步队列 0" in text
    assert not home.exists()
print("PASS isolated offline demo")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for name in install.LOCAL_FILES:
        stage_file(name, root)
    check_local = """
import sys
sys.path.insert(0,sys.argv[1])
from workkit_app.interfaces import dashboard as web
assert web.LOCAL_ONLY and "sync" not in sys.modules and "cryptography" not in sys.modules
web.roots=lambda:{}
web.METER.refresh=lambda **kwargs:{"ready":True}
db=web.wk.open_db()
db.execute("insert into sync_config values('vault','hidden')")
db.commit()
assert web.action(db,dict(op='state'))['repo'] is None
for op in ('sync','update','rollback','handoff','import','edit_skill','setting'):
    try:
        web.action(db,dict(op=op,key='device_share',body='1'))
    except ValueError:
        continue
    raise AssertionError(op)
web.action(db,dict(op='setting',key='mode',body='light'))
assert web.action(db,dict(op='state'))['mode']=='light'
db.close()
"""
    subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", check_local, str(root)],
        env=dict(os.environ, WORKKIT_HOME=str(root / "state"), CODEX_HOME=str(root / "codex")),
        check=True,
    )
print("PASS standalone dashboard without remote operations")

from types import SimpleNamespace

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "test full"
    codex = Path(tmp) / "codex"
    runtime = root / "runtime"
    args = SimpleNamespace(action="join", repo="user/private", prepare_only=True)
    with (
        patch.object(install, "ROOT", root),
        patch.object(install, "RUN", runtime),
        patch.dict(os.environ, {"CODEX_HOME": str(codex)}),
    ):
        os.environ.pop("WORKKIT_HOME", None)
        with patch.object(install.shutil, "which", return_value="mock-gh"):
            assert not install.full_plan("join", True)["blockers"]
            assert not root.exists()
            assert install.full_plan("refresh", True)["blockers"]
            install.install_local(False)
            before = files_in(runtime)
            hooks = codex / "hooks.json"
            original = hooks.read_bytes()
            realrun = subprocess.run

            def fake(cmd, **kwargs):
                if "pip" in cmd:
                    Path(cmd[cmd.index("--target") + 1]).mkdir()
                elif cmd[-1] == "selftest":
                    return realrun(cmd, **kwargs)
                elif cmd[-2:] == ["join", "user/private"]:
                    raise RuntimeError("mock pair failed")
                else:
                    raise AssertionError(cmd)

            with patch.object(install.subprocess, "run", side_effect=fake):
                try:
                    install.install_full(args)
                except RuntimeError as exc:
                    assert str(exc) == "mock pair failed"
                else:
                    raise AssertionError("expected pairing failure")
            assert before == files_in(runtime)
            assert hooks.read_bytes() == original

            def stage_files(stage):
                stage.mkdir()
                (stage / ".deps").mkdir()
                for name in install.RUNTIME_FILES:
                    stage_file(name, stage)
                (stage / "gh-path.txt").write_text("mock")
                (stage / "workkit_app/application/flows.py").write_text("# changed fixture")

            stage = root / "stage"
            stage_files(stage)
            _, hook = install.inspect_hooks()
            realreplace = os.replace

            def fail_once(src, dst):
                if src == stage / "sync.py" and dst == runtime / "sync.py":
                    raise OSError("mock locked file")
                realreplace(src, dst)

            with patch.object(install.os, "replace", side_effect=fail_once):
                try:
                    install.activate_full(stage, hook)
                except OSError as exc:
                    assert str(exc) == "mock locked file"
                else:
                    raise AssertionError("expected activation failure")
            assert before == files_in(runtime)
            assert hooks.read_bytes() == original
            stage = root / "second"
            stage_files(stage)
            install.activate_full(stage, hook)
            assert (runtime / "sync.py").exists() and hooks.read_bytes() == original
            assert install.full_plan("join", True)["dependencies"] == "reuse"
print("PASS preflight, pairing failure, activation rollback and local-to-full upgrade")
