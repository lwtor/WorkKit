"""Cross-platform installer. Run from a reviewed WorkKit checkout."""

import argparse
import datetime
import json
import os
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from workkit_app.infrastructure import desktop
from workkit_app.infrastructure.files import linked_path
from workkit_app.infrastructure.migrations import MIGRATIONS, version
from workkit_app.manifest import LOCAL_FILES, RUNTIME_FILES
from workkit_app.paths import ROOT as BASE
from workkit_app.paths import codex_home

ROOT = Path.home() / ".workkit"
RUN = ROOT / "runtime"
LABEL = "io.workkit.usersync"


def schedule(enable):
    if sys.platform == "win32":
        env = dict(
            os.environ,
            WK_EXE=str(Path(sys.executable).with_name("pythonw.exe")),
            WK_SYNC=str(RUN / "sync.py"),
        )
        add = """
$a=New-ScheduledTaskAction -Execute $env:WK_EXE -Argument ('-I -B "'+$env:WK_SYNC+'" worker')
$t=New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(15) -RepetitionInterval (New-TimeSpan -Minutes 2)
$l=New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName 'WorkKit-UserSync' -Action $a -Trigger @($t,$l) -Settings $s -Description 'WorkKit encrypted user sync' -Force | Out-Null
"""
        remove = "Unregister-ScheduledTask -TaskName 'WorkKit-UserSync' -Confirm:$false"
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "$ErrorActionPreference='Stop';" + (add if enable else remove),
            ],
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
        )
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
        domain = f"gui/{os.getuid()}"
        if path.exists():
            subprocess.run(["launchctl", "bootout", domain, str(path)], check=False)
        if enable:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(plistlib.dumps(agent()))
            subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)
        else:
            path.unlink(missing_ok=True)
    else:
        raise RuntimeError("Requires Windows or macOS")


def agent():
    return dict(
        Label=LABEL,
        ProgramArguments=[sys.executable, "-I", "-B", str(RUN / "sync.py"), "worker"],
        RunAtLoad=True,
        StartInterval=120,
        EnvironmentVariables={"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
    )


def copy(src, dest):
    payload = src.read_bytes()
    if dest.exists() and payload == dest.read_bytes():
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if dest.exists():
        backup = dest.with_suffix(
            ".bak-"
            + datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            + "-"
            + os.urandom(4).hex()
        )
        shutil.copy2(dest, backup)
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        temp = Path(scratch) / "copy"
        temp.write_bytes(payload)
        temp.chmod(0o600)
        os.replace(temp, dest)
    return (dest, backup, payload)


def rollback_local(changes):
    skipped = []
    for dest, backup, payload in reversed(changes):
        try:
            if linked_path(RUN, dest.relative_to(RUN)) or dest.read_bytes() != payload:
                skipped.append(dest.name)
                continue
            if backup is not None:
                os.replace(backup, dest)
            else:
                dest.unlink()
        except OSError:
            skipped.append(dest.name)
    if skipped:
        raise RuntimeError("Local rollback incomplete. Inspect: " + ", ".join(skipped))


def local_guard(status=None):
    if os.getenv("WORKKIT_HOME"):
        raise SystemExit("Unset WORKKIT_HOME before installing")
    if (RUN / "updater.json").exists() or (RUN / "sync.py").exists():
        raise SystemExit("Full runtime present. Use its existing installation method.")
    path = ROOT / "state.sqlite"
    if linked_path(ROOT, "state.sqlite"):
        raise SystemExit("Linked workspace database")
    if path.exists():
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute(
                "select 1 from sqlite_master where type='table' and name='sync_config'"
            ).fetchone():
                if db.execute("select 1 from sync_config where key in ('vault','rid')").fetchone():
                    raise SystemExit("Paired database present")
    hooks = codex_home() / "hooks.json"
    config = json.loads(hooks.read_text(encoding="utf-8-sig")) if hooks.exists() else {}
    expected = subprocess.list2cmdline(
        [os.path.abspath(sys.executable), "-I", str((RUN / "workkit.py").resolve())]
    )
    for event in ("SessionStart", "UserPromptSubmit", "Stop"):
        groups = config.get("hooks", {}).get(event, [])
        matches = [
            g
            for g in groups
            if any("workkit.py" in h.get("command", "").lower() for h in g.get("hooks", []))
        ]
        standard = {"hooks": [{"type": "command", "command": expected, "timeout": 5}]}
        if matches and matches != [standard]:
            raise SystemExit("Custom WorkKit hook in " + event + ". No changes made.")
        if status is not None:
            status[event] = "unchanged" if matches else "add"
    return hooks


def local_plan(prepare=False):
    files = {}
    events = {}
    blockers = []
    compatibility = version_plan(blockers)
    if sys.version_info < (3, 11):
        blockers.append("Python 3.11+ required")
    for name in LOCAL_FILES:
        src = BASE / name
        target = RUN / name
        if linked_path(BASE, name) or linked_path(RUN, name):
            blockers.append("Linked path " + name)
            continue
        if not src.is_file():
            blockers.append("Missing source " + name)
        elif target.is_symlink() or (target.exists() and not target.is_file()):
            blockers.append("Unexpected target " + name)
        elif not target.exists():
            files[name] = "create"
        else:
            files[name] = (
                "unchanged" if src.read_bytes() == target.read_bytes() else "backup-and-replace"
            )
    try:
        local_guard(events)
    except SystemExit as error:
        blockers.append(str(error))
    except (ValueError, OSError, sqlite3.Error, TypeError, AttributeError):
        blockers.append("Cannot verify existing local configuration")
    return dict(
        **compatibility,
        files=files,
        hooks={} if prepare else events,
        blockers=blockers,
        python="3.11+",
        packages=[],
        network=False,
        schedule=False,
    )


def disable_local():
    events = {}
    local_guard(events)
    if "unchanged" not in events.values():
        print("Local hooks already disabled.")
        return
    helper = RUN / "setup_hooks.py"
    if not helper.is_file() or helper.is_symlink():
        raise SystemExit("Local hook helper missing or linked")
    subprocess.run([sys.executable, "-I", "-B", str(helper), "remove"], check=True)
    print("Local hooks disabled. Restart Codex. Local records retained.")


def install_local(prepare):
    report = local_plan(prepare)
    if report["blockers"]:
        raise SystemExit(", ".join(report["blockers"]))
    hooks = local_guard()
    changes = []
    try:
        for name in LOCAL_FILES:
            if linked_path(BASE, name) or linked_path(RUN, name):
                raise RuntimeError("Linked file during install: " + name)
            change = copy(BASE / name, RUN / name)
            if change:
                changes.append(change)
        subprocess.run(
            [sys.executable, "-I", "-B", str(RUN / "kit.py"), "--help"],
            stdout=subprocess.DEVNULL,
            check=True,
        )
        if not prepare:
            local_guard()
            hooks.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [sys.executable, "-I", "-B", str(RUN / "setup_hooks.py"), "install"], check=True
            )
    except BaseException:
        rollback_local(changes)
        raise
    print("Local tools ready." if prepare else "Local hooks ready. Review in Codex /hooks.")


def inspect_hooks():
    hooks = codex_home() / "hooks.json"
    config = json.loads(hooks.read_text(encoding="utf-8-sig")) if hooks.exists() else {}
    allowed = [(RUN / "workkit.py").resolve()]
    if os.name == "nt":
        allowed.append(
            (
                Path.home()
                / "AppData/Local/Packages/OpenAI.Codex_2p2nqsd0c76g0/LocalCache/Local/WorkKit/p0.1/workkit.py"
            ).resolve()
        )
    commands = {
        subprocess.list2cmdline([os.path.abspath(sys.executable), "-I", str(p)]): p for p in allowed
    }
    found = []
    for event in ("SessionStart", "UserPromptSubmit", "Stop"):
        groups = config.get("hooks", {}).get(event, [])
        if not isinstance(groups, list):
            raise ValueError("Invalid hook groups")
        matches = [
            g
            for g in groups
            if any("workkit.py" in h.get("command", "").lower() for h in g.get("hooks", []))
        ]
        if matches:
            command = matches[0]["hooks"][0].get("command")
            expected = {"hooks": [{"type": "command", "command": command, "timeout": 5}]}
            if command not in commands or matches != [expected]:
                raise ValueError("Custom hook or different interpreter: " + event)
            found.append(commands[command])
    if found and (len(found) != 3 or len(set(found)) != 1):
        raise ValueError("Incomplete or mixed existing hooks")
    return hooks, found[0] if found else None


def file_version(directory):
    for name in ("workkit_app/__init__.py", "workkit.py", "upgrade.py"):
        path = directory / name
        if not linked_path(directory, name) and path.is_file():
            match = re.search(
                r'^VERSION\s*=\s*["\x27](\d+\.\d+\.\d+)["\x27]',
                path.read_text(encoding="utf8"),
                re.M,
            )
            if match:
                return match[1]
    return None


def version_plan(blockers):
    """Refuse incompatible upgrades before either installer writes runtime files."""
    current = target = schema = None
    try:
        current = file_version(RUN)
        target = file_version(BASE)
        if not target:
            blockers.append("Source version is missing")
        elif current and tuple(map(int, current.split("."))) > tuple(map(int, target.split("."))):
            blockers.append("Installed version is newer; refusing downgrade")
        state = ROOT / "state.sqlite"
        if linked_path(ROOT, "state.sqlite"):
            blockers.append("Linked workspace database")
        elif state.exists():
            with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                schema = version(db)
            if not 0 <= schema <= len(MIGRATIONS):
                blockers.append("Unsupported workspace schema; use a compatible WorkKit version")
    except (OSError, sqlite3.Error, ValueError):
        blockers.append("Cannot read installed version or database schema")
    return dict(
        installed=current,
        target=target,
        schema=schema,
        target_schema=len(MIGRATIONS),
        migration_pending=schema is not None and 0 <= schema < len(MIGRATIONS),
    )


def full_plan(intent, prepare):
    blockers = []
    if os.getenv("WORKKIT_HOME"):
        blockers.append("Unset WORKKIT_HOME before installing")
    if sys.version_info < (3, 11) or not shutil.which("gh"):
        blockers.append("Install Python 3.11+ and GitHub CLI")
    if not prepare and sys.platform not in ("darwin", "win32"):
        blockers.append("Scheduling requires Windows or macOS")
    compatibility = version_plan(blockers)
    files = {}
    for name in RUNTIME_FILES:
        src = BASE / name
        dst = RUN / name
        if linked_path(BASE, name) or linked_path(RUN, name):
            blockers.append("Linked path " + name)
            continue
        if not src.is_file() or src.is_symlink():
            blockers.append("Missing or linked source " + name)
        elif dst.is_symlink() or (dst.exists() and not dst.is_file()):
            blockers.append("Unexpected target " + name)
        elif not dst.exists():
            files[name] = "create"
        else:
            files[name] = "unchanged" if src.read_bytes() == dst.read_bytes() else "replace"
    if RUN.is_symlink() or (RUN / ".deps").is_symlink():
        blockers.append("Linked runtime not supported")
    paired = False
    hook_status = "check"
    try:
        _, hook = inspect_hooks()
        hook_status = "keep" if hook else "add"
        meta = RUN / "updater.json"
        if meta.exists() and not isinstance(json.loads(meta.read_bytes()), dict):
            raise ValueError("Invalid updater metadata")
        state = ROOT / "state.sqlite"
        if state.exists() and not linked_path(ROOT, "state.sqlite"):
            with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                if db.execute(
                    "select 1 from sqlite_master where type='table' and name='sync_config'"
                ).fetchone():
                    paired = bool(
                        db.execute(
                            "select 1 from sync_config where key='vault' and value!=''"
                        ).fetchone()
                    )
    except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError) as exc:
        blockers.append("Inspect existing hooks, metadata or database: " + type(exc).__name__)
    if intent == "refresh" and not paired:
        blockers.append("Refresh requires an existing paired database")
    if intent == "create" and paired:
        blockers.append("Already paired; use refresh")
    reuse = (RUN / ".deps").is_dir() and files.get("requirements.txt") == "unchanged"
    return dict(
        intent=intent,
        **compatibility,
        paired=paired,
        hooks=hook_status,
        dependencies="reuse" if reuse else "install",
        files=files,
        will_sync=True,
        will_schedule=not prepare,
        blockers=blockers,
    )


def stage_full(stage, report, args):
    for name in RUNTIME_FILES:
        (stage / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BASE / name, stage / name)
    libs = stage / ".deps"
    if report["dependencies"] == "reuse":
        shutil.copytree(RUN / ".deps", libs)
    else:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--target",
                str(libs),
                "-r",
                str(stage / "requirements.txt"),
            ],
            check=True,
        )
    (stage / "gh-path.txt").write_text(shutil.which("gh"), encoding="utf8")
    cmd = [sys.executable, "-I", "-B", str(stage / "sync.py")]
    subprocess.run(cmd + ["selftest"], check=True)
    subprocess.run(
        cmd + (["sync"] if args.action == "refresh" else [args.action, args.repo]), check=True
    )


def activate_full(stage, expected):
    hooks, existing = inspect_hooks()
    if existing != expected:
        raise RuntimeError("Hooks changed during setup")
    RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
    meta = RUN / "updater.json"
    previous = json.loads(meta.read_bytes()) if meta.exists() else {}
    dest = existing or RUN / "workkit.py"
    (stage / "updater.json").write_text(
        json.dumps(dict(hook=str(dest), paused=previous.get("paused", False))), encoding="utf8"
    )
    backup = ROOT / "install-backups" / os.urandom(8).hex()
    backup.mkdir(mode=0o700, parents=True)
    changed = []
    try:
        for name in (".deps", *RUNTIME_FILES, "gh-path.txt", "updater.json"):
            src = stage / name
            target = RUN / name
            if name == ".deps" and (stage / "reuse-deps").exists():
                continue
            if target.is_file() and src.is_file() and target.read_bytes() == src.read_bytes():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            old = None
            if target.exists():
                old = backup / name
                old.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, old)
            changed.append((target, old))
            os.replace(src, target)
        if existing and existing != (RUN / "workkit.py").resolve():
            copy(RUN / "workkit.py", existing)
        if not existing:
            hooks.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [sys.executable, "-I", "-B", str(RUN / "setup_hooks.py"), "install"], check=True
            )
    except BaseException:
        for target, old in reversed(changed):
            if target.exists():
                os.replace(target, stage / target.relative_to(RUN))
            if old:
                os.replace(old, target)
        raise


def restore_release():
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(RUN / "sync.py"), "restore-release"],
            capture_output=True,
            timeout=120,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        status = result.stdout.strip()
        if status in (b"ready", b"restored"):
            print("WorkKit release identity:", status.decode("ascii"))
        elif status != b"not-maintainer":
            raise ValueError("Unexpected restore status")
    except (subprocess.SubprocessError, OSError, ValueError):
        print("Release identity unavailable. Signing will retry automatically.", file=sys.stderr)


def install_full(args):
    report = full_plan(args.action, args.prepare_only)
    if report["blockers"]:
        raise SystemExit("; ".join(report["blockers"]))
    _, expected = inspect_hooks()
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        stage = Path(td)
        stage_full(stage, report, args)
        if report["dependencies"] == "reuse":
            (stage / "reuse-deps").touch()
        activate_full(stage, expected)
    if not args.prepare_only:
        restore_release()
        schedule(True)
        desktop.configure(RUN, "install")
    print("WorkKit installed. Review new hooks via /hooks, if requested.")


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "dashboard-on",
            "dashboard-off",
            "dashboard-remove",
            "plan-full",
            "disable-local",
            "plan-local",
            "local",
            "join",
            "create",
            "refresh",
            "enable",
            "disable",
        ],
    )
    parser.add_argument("repo", nargs="?")
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    if args.action.startswith("dashboard-"):
        if args.repo or args.prepare_only:
            parser.error("dashboard controls take no extra arguments")
        if args.action != "dashboard-remove" and not (RUN / "dashboard.py").is_file():
            parser.error("Install WorkKit first")
        return desktop.configure(RUN, args.action.split("-")[1])
    if args.action == "plan-full":
        intent = args.repo or "refresh"
        if intent not in ("join", "create", "refresh"):
            parser.error("plan-full expects join, create or refresh")
        report = full_plan(intent, args.prepare_only)
        print(json.dumps(report, indent=2))
        raise SystemExit(int(bool(report["blockers"])))
    if args.action == "disable-local":
        if args.repo or args.prepare_only:
            parser.error("disable-local takes no additional arguments")
        return disable_local()
    if args.action == "plan-local":
        if args.repo:
            parser.error("plan-local takes no repository")
        report = local_plan(args.prepare_only)
        print(json.dumps(report, indent=2))
        raise SystemExit(int(bool(report["blockers"])))
    if args.action == "local":
        if args.repo or sys.version_info < (3, 11):
            parser.error("local needs Python 3.11+ and no repository argument")
        return install_local(args.prepare_only)
    if args.action in ("enable", "disable"):
        return schedule(args.action == "enable")
    if args.action != "refresh" and not args.repo:
        parser.error("private owner/repo required")
    if args.action == "refresh" and args.repo:
        parser.error("refresh uses the paired repository")
    return install_full(args)
