"""Private GitHub repository transport; never handles decrypted content."""

import base64
import json
import re
import shutil
import subprocess
import time

from workkit_app.paths import ROOT

FILE = "workkit-v1.enc"


def gh(*args, body=None):
    pin = ROOT / "gh-path.txt"
    exe = pin.read_text(encoding="utf8").strip() if pin.exists() else shutil.which("gh")
    if not exe:
        raise RuntimeError("GitHub CLI missing")
    cmd = [exe, "api", "--hostname", "github.com", *args]
    if body is not None:
        cmd.extend(["--input", "-"])
    for attempt in range(3):
        cp = subprocess.run(
            cmd,
            input=json.dumps(body).encode() if body is not None else None,
            capture_output=True,
            timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if not cp.returncode or body is not None or b"HTTP 4" in cp.stderr:
            break
        time.sleep(1 + attempt)
    if cp.returncode:
        if b"HTTP 409" in cp.stderr or b"HTTP 422" in cp.stderr:
            raise FileExistsError("Concurrent update; retry")
        if b"HTTP 404" in cp.stderr:
            raise FileNotFoundError("GitHub object missing or inaccessible")
        raise ConnectionError("GitHub unavailable or denied; check gh auth status")
    return json.loads(cp.stdout)


class Remote:
    def __init__(self, repo, expected=None, filename=FILE):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise ValueError("Expected owner/repository")
        info = gh("repos/" + repo)
        if (
            info["visibility"] != "private"
            or not info["private"]
            or info["full_name"].lower() != repo.lower()
        ):
            raise PermissionError("Private repository required")
        self.id = str(info["id"])
        if expected and expected != self.id:
            raise PermissionError("Repository identity changed")
        self.path = f"repositories/{self.id}/contents/{filename}"
        self.branch = info["default_branch"]

    def read(self):
        obj = gh(self.path)
        if obj.get("encoding") != "base64":
            raise ValueError("Unexpected file or exceeded size")
        return obj["sha"], base64.b64decode(obj["content"])

    def put(self, sha, blob):
        body = dict(
            message="Store WorkKit sync key"
            if self.path.endswith("/keys/vault.key")
            else "Sync encrypted WorkKit data",
            content=base64.b64encode(blob).decode(),
            branch=self.branch,
        )
        if sha:
            body["sha"] = sha
        gh(self.path, "-X", "PUT", body=body)

    def select_file(self, filename: str) -> None:
        self.path = f"repositories/{self.id}/contents/{filename}"
