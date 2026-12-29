import os
import plistlib
import shlex
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from workkit_app.infrastructure import desktop as d
from workkit_app.manifest import LOCAL_FILES
from workkit_app.paths import ROOT


def test_mac_launcher_with_spaces(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    home = tmp_path / "Work Kit's user"
    root = home / ".workkit/runtime"
    files = d.mac_files(home, root)
    info, script, agent = files
    assert plistlib.loads(files[info])["CFBundleExecutable"] == script.name
    launch = plistlib.loads(files[agent])
    assert launch["RunAtLoad"]
    assert launch["ProgramArguments"] == [
        sys.executable,
        "-I",
        "-B",
        str(root / "dashboard.py"),
        "--watch",
    ]
    assert shlex.split(files[script].decode().splitlines()[1]) == [
        "exec",
        *d.command(root, "--open"),
    ]
    calls = []
    monkeypatch.setattr(d.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    monkeypatch.setattr(d.os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(d.Path, "home", lambda: home)
    d.configure(root, "install")
    assert agent.exists() and script.exists()
    if os.name == "posix":
        assert os.access(script, os.X_OK)
    d.configure(root, "off")
    d.configure(root, "install")
    assert script.exists() and not agent.exists()
    d.configure(root, "on")
    assert agent.exists()
    d.configure(root, "remove")
    assert not info.parent.parent.exists() and not agent.exists()
    assert sum(c[1] == "bootstrap" for c in calls) == 2


def test_windows_registration(tmp_path, monkeypatch):
    exe = tmp_path / "pythonw.exe"
    exe.touch()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    calls = []
    monkeypatch.setattr(d.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)))
    root = tmp_path / "runtime"
    d.configure(root, "install")
    cmd, kw = calls[0]
    assert "Hidden" in cmd and kw["env"]["WK_EXE"] == str(exe)
    assert "AtLogOn" in cmd[-1] and "WorkKit.lnk" in cmd[-1]
    assert d.command(root, "--managed")[0] == str(exe)
    if os.name == "nt":
        assert kw["creationflags"] & subprocess.CREATE_NO_WINDOW
    d.configure(root, "off")
    d.configure(root, "install")
    assert calls[-1][1]["env"]["WK_ACTION"] == "off"


def test_foreign_listener_never_opens(workspace, monkeypatch):
    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/")
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), Redirect) as server:
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            monkeypatch.setattr(
                d.subprocess, "Popen", lambda *a, **k: pytest.fail("foreign listener")
            )
            with pytest.raises(RuntimeError):
                d.open_page(server.server_port, timeout=1)
        finally:
            server.shutdown()


def test_watch_restarts_managed_service(workspace, monkeypatch):
    root = workspace / "runtime with spaces"
    for name in LOCAL_FILES:
        dest = root / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes((ROOT / name).read_bytes())
    monkeypatch.setattr(d, "ROOT", root)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setenv("WORKKIT_PORT", str(port))
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    children = []
    spawn = subprocess.Popen

    def track(*args, **kwargs):
        kwargs["stderr"] = None
        proc = spawn(*args, **kwargs)
        children.append(proc)
        return proc

    monkeypatch.setattr(d.subprocess, "Popen", track)

    def wait_ready(before=b""):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if d.probe(port) == "ready" and d.marker(port).read_bytes() != before:
                return d.marker(port).read_bytes()
            time.sleep(0.15)
        pytest.fail(
            f"dashboard not ready: {d.probe(port)}, children={[c.poll() for c in children]}, marker={d.marker(port).exists()}"
        )

    thread = threading.Thread(target=d.watch, daemon=True)
    thread.start()
    try:
        first = wait_ready()
        children[0].kill()
        assert wait_ready(first) != first
        assert len(children) == 2
        urls = []
        monkeypatch.setattr(d, "open_browser", urls.append)
        d.open_once(port)
        d.open_once(port)
        assert urls == [f"http://127.0.0.1:{port}/"] and len(children) == 2
    finally:
        (workspace / "dashboard-generation").write_bytes(b"disabled")
        thread.join(10)
        for proc in children:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    assert not thread.is_alive()
    assert d.probe(port) != "ready"


def test_bind_without_dns(monkeypatch):
    from workkit_app.interfaces.dashboard import DashboardServer

    monkeypatch.setattr(socket, "getfqdn", lambda *_: pytest.fail("unexpected DNS"))
    with DashboardServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:
        assert server.server_name == "127.0.0.1"
        assert server.server_port > 0
