"""macOS CI: exercise an isolated launchd job and the actual app bundle without opening a browser."""

import os
import plistlib
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from workkit_app.infrastructure import desktop
from workkit_app.paths import ROOT

assert sys.platform == "darwin"
with tempfile.TemporaryDirectory(prefix="WorkKit Desktop ") as folder:
    home = Path(folder)
    os.environ["WORKKIT_HOME"] = str(home / "state")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    os.environ["WORKKIT_PORT"] = str(port)
    desktop.LABEL += ".test" + str(os.getpid())
    files = desktop.mac_files(home, ROOT)
    info, script, plist = files
    payload = plistlib.loads(files[plist])
    payload["EnvironmentVariables"].update(
        WORKKIT_HOME=os.environ["WORKKIT_HOME"],
        CODEX_HOME=str(home / "codex"),
        WORKKIT_PORT=str(port),
    )
    files[plist] = plistlib.dumps(payload)
    for path, data in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    script.chmod(0o755)
    subprocess.run(["plutil", "-lint", str(info), str(plist)], check=True)
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)
    try:
        for _ in range(80):
            if desktop.probe(port) == "ready":
                break
            time.sleep(0.25)
        if desktop.probe(port) != "ready":
            details = subprocess.run(
                ["launchctl", "print", domain + "/" + payload["Label"]],
                capture_output=True,
                text=True,
            )
            print(
                [
                    line.strip()
                    for line in details.stdout.splitlines()
                    if line.strip().startswith(("state =", "last exit code =", "runs ="))
                ]
            )
            subprocess.run(
                [sys.executable, "-I", "-B", str(ROOT / "dashboard.py"), "--managed"],
                env=dict(os.environ, **payload["EnvironmentVariables"]),
                timeout=10,
                check=True,
            )
            raise AssertionError("LaunchAgent did not become ready")
        first = desktop.marker(port).read_bytes()
        # LaunchServices runs the generated entry with a test-only browser stub.
        import shlex

        stub = home / "open-browser.py"
        stub.write_text(
            "import runpy,sys,webbrowser,pathlib\nwebbrowser.open=lambda url:pathlib.Path("
            + repr(str(home / "opened"))
            + ").write_text(url)\nsys.argv=sys.argv[1:]\nrunpy.run_path(sys.argv[0],run_name='__main__')\n"
        )
        cmd = desktop.command(ROOT, "--open")
        cmd.insert(3, str(stub))
        script.write_text(
            "#!/bin/sh\nexport WORKKIT_HOME="
            + shlex.quote(os.environ["WORKKIT_HOME"])
            + " WORKKIT_PORT="
            + str(port)
            + "\nexec "
            + shlex.join(cmd)
            + "\n"
        )
        subprocess.run(["open", "-n", "-W", str(info.parent.parent)], check=True, timeout=35)
        assert (home / "opened").read_text() == f"http://127.0.0.1:{port}/"
        assert desktop.marker(port).read_bytes() == first
        print("PASS macOS launchd, app entry, browser URL and instance reuse")
    finally:
        subprocess.run(["launchctl", "bootout", domain, str(plist)], check=True)
