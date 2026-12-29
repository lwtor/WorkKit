"""WorkKit patch releases: verify first, stage, then install with rollback."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from workkit_app import VERSION
from workkit_app.infrastructure.files import linked_path
from workkit_app.manifest import RUNTIME_FILES as FILES
from workkit_app.paths import ROOT

ORIGIN = "lwtor/WorkKit"
PUBLIC = "AGGbGwXAu/j4mWataJ5BIC3Mp306Gbwd2VEJB9rqJvw="


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def manifest(root, version):
    return {
        "version": version,
        "repo": ORIGIN,
        "files": {f: digest((root / f).read_bytes()) for f in FILES},
    }


def verify(release, public=PUBLIC, current=VERSION):
    if release.get("draft") or release.get("prerelease"):
        return None
    obj = json.loads(release["body"].replace("\r\n", "\n").split("WORKKIT-SIGNATURE-V1\n")[-1])
    info = obj["manifest"]
    Ed25519PublicKey.from_public_bytes(base64.b64decode(public)).verify(
        base64.b64decode(obj["signature"]), canonical(info)
    )
    version = info["version"]
    if (
        not re.fullmatch(r"\d+\.\d+\.\d+", version)
        or release["tag_name"] != "v" + version
        or info["repo"] != ORIGIN
    ):
        raise ValueError("Invalid signed release")

    def parse(x):
        return tuple(map(int, x.split("-")[0].split("."))) + ("-" not in x,)

    if parse(version) <= parse(current):
        return None
    if set(info["files"]) != set(FILES):
        raise ValueError("Unknown release layout")
    if parse(version)[:2] != parse(current)[:2]:
        raise ValueError("Manual feature upgrade required")
    return info


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def health(root):
    subprocess.run(
        [sys.executable, "-I", "-B", str(root / "sync.py"), "selftest"],
        check=True,
        timeout=25,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def deploy(root, hook, info, download, check=health):
    if any(linked_path(root, name) for name in (*FILES, "rollback")):
        raise ValueError("Linked runtime path")
    data = {name: download(name) for name in FILES}
    for name, buf in data.items():
        if digest(buf) != info["files"][name]:
            raise ValueError("Release file mismatch: " + name)
        if name.endswith(".py"):
            compile(buf, name, "exec")
    if digest((root / "requirements.txt").read_bytes()) != info["files"]["requirements.txt"]:
        raise ValueError("Dependency change requires refresh")
    if hook != root / "workkit.py" and digest(hook.read_bytes()) != digest(
        (root / "workkit.py").read_bytes()
    ):
        raise ValueError("Custom hook changed, refresh manually")
    targets = {root / n: buf for n, buf in data.items()}
    targets[hook] = data["workkit.py"]
    backup = root / "rollback" / (str(time.time_ns()))
    backup.mkdir(parents=True)
    previous = {}
    for file in targets:
        previous[file] = file.read_bytes()
        relative = file.relative_to(root) if file.is_relative_to(root) else Path("external-hook.py")
        saved = backup / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes(previous[file])
    try:
        for target, buf in targets.items():
            if target.name != "sync.py":
                atomic(target, buf)
        atomic(root / "sync.py", data["sync.py"])
        check(root)
    except BaseException:
        for target, buf in previous.items():
            atomic(target, buf)
        raise
    return backup.name


def check_latest(api, force=False):
    meta = ROOT / "updater.json"
    if not meta.exists():
        return "not-installed"
    state = json.loads(meta.read_text(encoding="utf8"))
    if state.get("paused"):
        return "paused"
    if not force and time.time() - state.get("checked", 0) < 86400:
        return "scheduled"
    release = api("repos/" + ORIGIN + "/releases/latest")
    info = verify(release)
    if info:

        def fetch(name):
            local = ROOT / name
            if local.is_file():
                buf = local.read_bytes()
                if digest(buf) == info["files"][name]:
                    return buf
            obj = api("repos/" + ORIGIN + "/contents/" + name + "?ref=" + release["tag_name"])
            return base64.b64decode(obj["content"])

        state["backup"] = deploy(ROOT, Path(state["hook"]), info, fetch)
    state["checked"] = int(time.time())
    atomic(meta, canonical(state))
    return info["version"] if info else "up-to-date"


def control(op):
    path = ROOT / "updater.json"
    cfg = json.loads(path.read_text(encoding="utf8"))
    if op == "rollback":
        label = cfg.get("backup", "")
        if not label.isdigit():
            raise ValueError("No previous release")
        backup = ROOT / "rollback" / label
        info = manifest(backup, "local")
        deploy(ROOT, Path(cfg["hook"]), info, lambda n: (backup / n).read_bytes())
        cfg.pop("backup")
    cfg["paused"] = op != "resume"
    atomic(path, canonical(cfg))
