"""Offline repository fingerprints for evidence counting, never access control."""

import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from workkit_app.domain.identity import digest


def fingerprint(remote: str) -> str | None:
    remote = remote.strip()
    scp = re.fullmatch(r"(?:[\w.-]+@)?([\w.-]+):([^/].*)", remote)
    if scp and len(scp[1]) > 1:
        remote = f"ssh://{scp[1]}/{scp[2]}"
    try:
        url = urlsplit(remote)
        host, port = url.hostname, url.port
    except ValueError:
        return None
    if not host or url.scheme not in {"ssh", "https", "http", "git"}:
        return None
    path = url.path.strip("/").removesuffix(".git")
    if len(path.split("/")) < 2 or any(p in ("", ".", "..") for p in path.split("/")):
        return None
    if host == "github.com":
        path = path.lower()
    default = {"ssh": 22, "https": 443, "http": 80, "git": 9418}
    suffix = f":{port}" if port and port != default[url.scheme] else ""
    return digest(f"{host}{suffix}/{path}")


def repository_key(cwd: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "config", "--local", "--no-includes", "--get-all", "remote.origin.url"],
            cwd=cwd,
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            capture_output=True,
            timeout=0.35,
            check=True,
        )
        lines = result.stdout.decode().splitlines()
        return fingerprint(lines[0]) if len(lines) == 1 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def root_for(cwd: str) -> Path | None:
    """Find the closest checkout without following a worktree's .git pointer."""
    try:
        here = Path(cwd).resolve(strict=True)
        if here.is_dir():
            for directory in (here, *here.parents):
                marker = directory / ".git"
                if marker.is_dir() or marker.is_file():
                    return directory
    except (OSError, RuntimeError, ValueError):
        pass
    return None
