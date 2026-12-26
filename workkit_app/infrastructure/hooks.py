import datetime
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def merge(cfg, script, remove=False):
    events = cfg.get("hooks", {}) if remove else cfg.setdefault("hooks", {})
    cmd = subprocess.list2cmdline([sys.executable, "-I", str(script)])
    for name in ("SessionStart", "UserPromptSubmit", "Stop"):
        groups = events.get(name, []) if remove else events.setdefault(name, [])
        ours = {"hooks": [{"type": "command", "command": cmd, "timeout": 5}]}
        if remove:
            if ours in groups:
                groups.remove(ours)
        elif ours not in groups:
            groups.append(ours)
    return cfg


def main():
    assert sys.argv[1:] in (["install"], ["remove"])
    root = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    from workkit_app.paths import ROOT

    script = ROOT / "workkit.py"
    path = root / "hooks.json"
    exists = path.exists()
    original = path.read_bytes() if exists else b"{}"
    old = json.loads(original.decode("utf-8-sig"))
    new = merge(json.loads(original.decode("utf-8-sig")), script, sys.argv[1] == "remove")
    if new == old:
        print("unchanged")
        sys.exit()
    tmp = path.with_suffix(".workkit.tmp")
    with tmp.open("x", encoding="utf8") as f:
        json.dump(new, f, ensure_ascii=False, indent=2)
    if path.exists() != exists:
        raise RuntimeError("configuration changed")
    if exists:
        if path.read_bytes() != original:
            raise RuntimeError("configuration changed")
        backup = root / (
            "hooks.json.workkit-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".bak"
        )
        shutil.copy2(path, backup)
        print(backup)
    tmp.replace(path)
    print({k: len(v) for k, v in new["hooks"].items()})
