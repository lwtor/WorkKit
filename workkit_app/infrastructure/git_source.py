"""Materialize tracked Git blobs only. Never check out files or run repository scripts."""

import os
import re
import subprocess
from pathlib import Path

from workkit_app.infrastructure.files import check_part


def extract(repository: str, subdir: str, temp: Path, limit: int) -> tuple[Path, str]:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", subdir):
        raise ValueError("Use a simple repository-relative skill directory")
    folder = temp / "repository"
    local = Path(repository)
    if local.is_dir():
        origin = str(local.resolve())
    elif re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", repository):
        origin = repository
    else:
        raise ValueError("Expected a local Git repository or HTTPS GitHub URL")

    def git(*args: str) -> bytes:
        try:
            return subprocess.run(
                ["git", *args],
                cwd=temp,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=60,
                check=True,
            ).stdout
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise ValueError(
                "Git read failed; check repository, directory and connectivity"
            ) from exc

    git("clone", "--no-checkout", "--no-local", "--depth=1", "--", origin, str(folder))
    sha = git("-C", str(folder), "rev-parse", "HEAD").decode().strip()
    rows = git("-C", str(folder), "ls-tree", "-rlz", sha, "--", subdir + "/").split(b"\0")
    if not 1 < len(rows) <= 513:
        raise ValueError("Missing or excessive Git files")
    root = temp / "input"
    files = []
    for row in rows[:-1]:
        info, raw = row.split(b"\t", 1)
        mode, kind, oid, size = info.split()
        name = raw.decode()
        if (
            mode not in (b"100644", b"100755")
            or kind != b"blob"
            or not name.startswith(subdir + "/")
        ):
            raise ValueError("Unsupported Git entry")
        limit -= int(size)
        if limit < 0:
            raise ValueError("Oversized Git package")
        parts = name.split("/")
        for part in parts:
            check_part(part)
        files.append((root.joinpath(*parts), oid.decode(), mode))
    for path, blob_id, mode in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(git("-C", str(folder), "cat-file", "blob", blob_id))
        if mode == b"100755":
            path.chmod(0o700)
    return root / subdir, f"{origin}@{sha}/{subdir}"
