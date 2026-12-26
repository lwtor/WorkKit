"""Read and validate complete skill trees without running their contents."""

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory
from typing import Any

from workkit_app.application.skill_files import inspect_skill, resource_status
from workkit_app.infrastructure.files import check_part, linked

LIMIT = 16 * 1024 * 1024


def validate_name(name: str) -> None:
    if len(name) > 64 or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        raise ValueError("Invalid skill name")
    check_part(name)


@dataclass(frozen=True)
class Package:
    name: str
    files: dict[str, bytes]
    executable: tuple[str, ...]

    def manifest(self) -> dict[str, str]:
        return {
            key: ("x:" if key in self.executable else "f:") + hashlib.sha256(value).hexdigest()
            for key, value in self.files.items()
        }

    @property
    def revision(self) -> str:
        return hashlib.sha256(json.dumps(self.manifest(), sort_keys=True).encode()).hexdigest()

    def write(self, dest: Path) -> None:
        dest.mkdir(mode=0o700)
        for key, content in self.files.items():
            path = dest / key
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(content)
            path.chmod(0o700 if key in self.executable else 0o600)


def read_package(folder: Path) -> Package:
    validate_name(folder.name)
    if linked(folder) or not folder.is_dir():
        raise ValueError("Expected a regular skill folder")
    files = {}
    executable = []
    names: set[str] = set()
    remaining = LIMIT
    pending = [folder]
    while pending:
        parent = pending.pop()
        for path in parent.iterdir():
            check_part(path.name)
            key = path.relative_to(folder).as_posix()
            norm = unicodedata.normalize("NFC", key).casefold()
            if linked(path) or norm in names or len(names) >= 512 or len(key) > 200:
                raise ValueError("Linked, colliding or excessive package paths")
            names.add(norm)
            if path.is_dir():
                if not any(path.iterdir()):
                    raise ValueError("Empty subdirectories are not supported")
                pending.append(path)
                continue
            if not path.is_file() or path.stat().st_nlink != 1:
                raise ValueError("Expected ordinary unlinked files")
            with path.open("rb") as stream:
                content = stream.read(remaining + 1)
            remaining -= len(content)
            if remaining < 0:
                raise ValueError("Package exceeds 16 MiB")
            if re.search(
                rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}|sk-[a-zA-Z0-9_-]{32,}",
                content,
            ):
                raise ValueError("Possible credential in " + key)
            files[key] = content
            if os.name != "nt" and path.stat().st_mode & 0o111:
                executable.append(key)
    if "SKILL.md" not in files:
        raise ValueError("Missing SKILL.md")
    package = Package(folder.name, files, tuple(sorted(executable)))
    # Validate exactly the bytes which would be installed.
    with TemporaryDirectory() as temp:
        copy = Path(temp) / folder.name
        package.write(copy)
        report = inspect_skill(copy / "SKILL.md")
        if report["issues"]:
            raise ValueError(", ".join(report["issues"]))
        text = files["SKILL.md"].decode("utf-8-sig")
        refs = re.findall(r"\]\(<?([^\s)>]+)", text) + re.findall(
            r"`((?:scripts|assets|references)/[^`]+)`", text
        )
        for ref in refs:
            status = resource_status(copy, ref)
            if status not in (None, "local-dependency"):
                raise ValueError(f"{status}: {ref}")
    return package


def import_folder(db: Connection, folder: Path, origin: str | None = None) -> dict[str, Any]:
    from workkit_app.infrastructure.catalog import save

    snapshot = read_package(folder)
    save(
        db,
        snapshot.name,
        snapshot.revision,
        origin or str(folder.resolve()),
        snapshot.files,
        snapshot.executable,
    )
    return {
        "name": snapshot.name,
        "revision": snapshot.revision,
        "files": sorted(snapshot.files),
        "executable": snapshot.executable,
    }


def load(db: Connection, name: str, revision: str) -> Package:
    validate_name(name)
    rows = db.execute(
        "select path,body,executable from contents where name=? and revision=? order by path",
        (name, revision),
    ).fetchall()
    if not rows:
        raise ValueError("Unknown package revision")
    for key, _, _ in rows:
        for part in key.split("/"):
            check_part(part)
    package = Package(
        name, {key: value for key, value, _ in rows}, tuple(key for key, _, flag in rows if flag)
    )
    if package.revision != revision:
        raise ValueError("Package integrity check failed")
    return package


def compare(before: Package, after: Package) -> list[dict[str, str]]:
    """Bound the cost of line comparisons, including generated and binary files."""
    import difflib

    left, right = before.manifest(), after.manifest()
    changes = []
    for key in sorted(left.keys() | right.keys()):
        if left.get(key) == right.get(key):
            continue
        change = {"path": key, "old": left.get(key, ""), "new": right.get(key, "")}
        changes.append(change)
        old, new = before.files.get(key, b""), after.files.get(key, b"")
        if old == new:
            continue
        if (
            max(len(old), len(new)) > 65536
            or b"\x00" in old + new
            or max(old.count(b"\n"), new.count(b"\n")) > 1000
        ):
            change["preview"] = "binary or large"
            continue
        try:
            lines = difflib.unified_diff(
                old.decode().splitlines(True),
                new.decode().splitlines(True),
                fromfile="before/" + key,
                tofile="after/" + key,
            )
            change["diff"] = "".join(lines)
        except UnicodeError:
            change["preview"] = "binary"
    return changes


def preview_changes(home: Path, name: str, old: str, new: str) -> list[dict[str, str]]:
    from workkit_app.infrastructure.catalog import read_catalog

    if not all(
        isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in (old, new)
    ) or not isinstance(name, str):
        raise ValueError("Invalid package comparison")
    with read_catalog(home) as db:
        changes = compare(load(db, name, old), load(db, name, new))
    remaining = 65536
    for item in changes:
        text = item.get("diff", "")
        if len(text) > remaining:
            item.pop("diff", None)
            item["preview"] = "limit"
        else:
            remaining -= len(text)
    return changes
