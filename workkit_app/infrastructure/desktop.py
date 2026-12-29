"""Per-user dashboard entry points, independent of pairing and sync."""

import http.client
import os
import plistlib
import secrets
import shlex
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from workkit_app.paths import ROOT, dashboard_port, workspace_home

LABEL = "io.workkit.dashboard"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BUSY = 73
RELOAD = 75


def command(root, mode):
    exe = Path(sys.executable)
    if sys.platform == "win32":
        exe = exe.with_name("pythonw.exe")
        if not exe.is_file():
            raise RuntimeError("WorkKit requires pythonw.exe")
    args = [str(exe), "-I", "-B", str(root / "dashboard.py"), mode]
    if "--local" in sys.argv and mode in ("--watch", "--managed"):
        args.append("--local")
    return args


def marker(port):
    return workspace_home() / f"dashboard-{port}.id"


def generation():
    try:
        return (workspace_home() / "dashboard-generation").read_bytes()
    except FileNotFoundError:
        return b""


def probe(port):
    """Never follow redirects or use the user's proxy for local readiness."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        conn.request("GET", "/workkit-ready")
        resp = conn.getresponse()
        expected = "local" if "--local" in sys.argv or not (ROOT / "sync.py").is_file() else "full"
        if resp.status == 200 and resp.headers.get("X-WorkKit-Mode") == expected:
            value = marker(port).read_bytes()
            if len(value) == 48 and secrets.compare_digest(resp.read(49), value):
                return "ready"
        return "occupied"
    except ConnectionRefusedError:
        return "absent"
    except (OSError, http.client.HTTPException):
        return "unknown"
    finally:
        conn.close()


def watch():
    """One supervisor per bound service; back off after failures, never loop on a foreign port."""
    epoch = generation()
    failures = 0
    while generation() == epoch:
        start = time.monotonic()
        child = subprocess.Popen(
            command(ROOT, "--managed"),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=HIDDEN,
        )
        try:
            while child.poll() is None:
                if generation() != epoch:
                    child.terminate()
                    child.wait(timeout=5)
                    return
                time.sleep(1)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
        if child.returncode in (0, BUSY):
            return
        if time.monotonic() - start > 120:
            failures = 0
        if failures >= 3:
            return
        time.sleep(2**failures)
        failures += 1


def open_page(port, timeout=15):
    state = probe(port)
    if state in ("absent", "unknown"):
        subprocess.Popen(
            command(ROOT, "--watch"),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=HIDDEN,
            start_new_session=sys.platform != "win32",
        )
    end = time.monotonic() + timeout
    while state not in ("ready", "occupied") and time.monotonic() < end:
        time.sleep(0.15)
        state = probe(port)
    if state != "ready":
        raise RuntimeError(
            f"无法确认本机 {port} 端口上的 WorkKit 服务。请检查端口占用或重新安装工作台入口。"
        )
    open_browser(f"http://127.0.0.1:{port}/")


def open_browser(url):
    if sys.platform == "win32":
        os.startfile(url)
    elif not webbrowser.open(url):
        raise RuntimeError("请在浏览器打开 " + url)


def open_once(port):
    # Only one click starts a process or opens a browser while the service warms up.
    path = marker(port).with_suffix(".open")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            import errno

            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return
            raise
        if (
            stream.read(1)
            and 0 <= time.time() - path.stat().st_mtime < 1.5
            and probe(port) == "ready"
        ):
            return
        open_page(port)
        stream.seek(0)
        stream.truncate()
        stream.write(b"1")


def launch():
    if "--watch" in sys.argv:
        watch()
        return True
    if "--open" not in sys.argv:
        return False
    try:
        open_once(dashboard_port())
    except (OSError, ValueError, RuntimeError) as exc:
        if sys.platform == "win32" and sys.stderr is None:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, str(exc), "WorkKit", 16)
        elif sys.platform == "darwin":
            subprocess.run(
                [
                    "/usr/bin/osascript",
                    "-e",
                    "on run args",
                    "-e",
                    'display alert "WorkKit" message (item 1 of args)',
                    "-e",
                    "end run",
                    str(exc),
                ],
                check=False,
            )
        raise SystemExit(str(exc)) from None
    return True


WIN = r"""
$ErrorActionPreference='Stop'
$task='WorkKit-Dashboard'
$path=Join-Path ([Environment]::GetFolderPath('Programs')) 'WorkKit.lnk'
$ws=New-Object -ComObject WScript.Shell
$link=$ws.CreateShortcut($path)
if ((Test-Path -LiteralPath $path) -and $link.Description -ne 'WorkKit local dashboard') { throw 'Existing shortcut is not managed by WorkKit' }
$old=Get-ScheduledTask -TaskName $task -TaskPath '\' -ErrorAction SilentlyContinue
if ($old -and $old.Description -ne 'WorkKit local dashboard') {throw 'Unmanaged dashboard task'}
if ($old) {
    Stop-ScheduledTask -InputObject $old
    Unregister-ScheduledTask -InputObject $old -Confirm:$false
}
if ($env:WK_ACTION -eq 'remove') {
    if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path}
    exit
}
$link.TargetPath=$env:WK_EXE
$link.Arguments='-I -B "'+$env:WK_ENTRY+'" --open'
$link.WorkingDirectory=Split-Path -Parent $env:WK_ENTRY
$link.Description='WorkKit local dashboard'
$link.Save()
if ($env:WK_ACTION -eq 'on') {
    $user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
    $a=New-ScheduledTaskAction -Execute $env:WK_EXE -Argument ('-I -B "'+$env:WK_ENTRY+'" --watch')
    $t=New-ScheduledTaskTrigger -AtLogOn -User $user
    $s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable
    $p=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $task -Action $a -Trigger $t -Settings $s -Principal $p -Description 'WorkKit local dashboard' -Force | Out-Null
    Start-ScheduledTask -TaskName $task
}
"""


def mac_files(home, root):
    app = home / "Applications" / "WorkKit.app" / "Contents"
    agent = home / "Library" / "LaunchAgents" / (LABEL + ".plist")
    props = dict(
        CFBundleExecutable="WorkKit",
        CFBundleIdentifier=LABEL + ".open",
        CFBundleName="WorkKit",
        CFBundlePackageType="APPL",
        LSUIElement=True,
    )
    launch = dict(
        Label=LABEL,
        ProgramArguments=command(root, "--watch"),
        RunAtLoad=True,
        EnvironmentVariables={"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
    )
    script = "#!/bin/sh\nexec " + shlex.join(command(root, "--open")) + "\n"
    return {
        app / "Info.plist": plistlib.dumps(props),
        app / "MacOS" / "WorkKit": script.encode(),
        agent: plistlib.dumps(launch),
    }


def mac(root, action):
    files = mac_files(Path.home(), root)
    info, exe, agent = files
    if info.parent.parent.exists() and (
        not info.is_file()
        or plistlib.loads(info.read_bytes()).get("CFBundleIdentifier") != LABEL + ".open"
    ):
        raise RuntimeError("Unmanaged WorkKit.app")
    domain = "gui/" + str(os.getuid())
    if agent.exists():
        if plistlib.loads(agent.read_bytes()).get("Label") != LABEL:
            raise RuntimeError("Unmanaged LaunchAgent")
        subprocess.run(
            ["launchctl", "bootout", domain, str(agent)], check=False, capture_output=True
        )
    for path, data in files.items():
        if path.is_symlink():
            raise RuntimeError("Linked launcher file")
        if action == "remove" or (path == agent and action == "off"):
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    if action == "remove":
        for directory in (exe.parent, info.parent, info.parent.parent):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        return
    exe.chmod(0o755)
    if action == "on":
        subprocess.run(["launchctl", "bootstrap", domain, str(agent)], check=True)


def configure(root, action):
    if action not in ("on", "off", "remove", "install"):
        raise ValueError(action)
    flag = root.parent / "dashboard-disabled"
    if action == "install":
        action = "off" if flag.exists() else "on"
    root.parent.mkdir(parents=True, exist_ok=True)
    (root.parent / "dashboard-generation").write_bytes(secrets.token_bytes(16))
    if sys.platform == "win32":
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-Command",
                WIN,
            ],
            creationflags=HIDDEN,
            env=dict(
                os.environ,
                WK_ACTION=action,
                WK_EXE=command(root, "--open")[0],
                WK_ENTRY=str(root / "dashboard.py"),
            ),
            check=True,
            timeout=60,
        )
    elif sys.platform == "darwin":
        mac(root, action)
    else:
        raise RuntimeError("Requires Windows or macOS")
    if action == "on":
        flag.unlink(missing_ok=True)
    else:
        flag.touch()
