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
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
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


def main_checkout(root: Path) -> Path:
    """Only accept linked worktrees verified in both directions by Git's local metadata."""
    marker = root / ".git"
    try:
        if not marker.is_file() or marker.is_symlink() or marker.stat().st_size > 4096:
            return root
        raw = marker.read_text().strip()
        if not raw.startswith("gitdir: "):
            return root
        entry = (root / raw[8:]).resolve(strict=True)
        if entry.parent.name != "worktrees" or entry.parent.parent.name != ".git":
            return root
        back = entry / "gitdir"
        if back.is_symlink() or back.stat().st_size > 4096:
            return root
        if (entry / back.read_text().strip()).resolve(strict=True) == marker:
            return entry.parent.parent.parent
    except (OSError, RuntimeError, ValueError):
        pass
    return root
