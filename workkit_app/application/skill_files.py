"""Skill inspection and managed distribution."""

import hashlib
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Any, Iterator

from workkit_app.infrastructure.files import linked


def inspect_skill(path: Path) -> dict[str, Any]:
    issues = []
    fields = {}
    raw = b""
    if linked(path) or linked(path.parent) or not path.is_file():
        issues.append("unreadable")
    else:
        try:
            with path.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                issues.append("too-large")
            else:
                lines = raw.decode("utf-8-sig").splitlines()
                if not lines or lines[0] != "---" or "---" not in lines[1:]:
                    issues.append("frontmatter")
                else:
                    end = lines.index("---", 1)
                    for line in lines[1:end]:
                        key, sep, value = line.partition(":")
                        if sep and key in ("name", "description"):
                            if key in fields:
                                issues.append("duplicate-" + key)
                            fields[key] = value.strip().strip("'\"").strip()
                    if not any(line.strip() for line in lines[end + 1 :]):
                        issues.append("empty-body")
        except (OSError, UnicodeError):
            issues.append("unreadable")
    name = fields.get("name", "")
    desc = fields.get("description", "")
    if len(name) > 64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name):
        issues.append("name")
    elif name != path.parent.name:
        issues.append("directory-mismatch")
    if not desc or len(desc) > 1024 or desc.startswith(("#", "|", ">")):
        issues.append("description")
    return dict(
        sha256=hashlib.sha256(raw).hexdigest(),
        path=str(path),
        name=name,
        description=desc,
        issues=issues,
    )


def audit(root: Path) -> list[dict[str, Any]]:
    if linked(root) or not root.is_dir():
        raise ValueError("Expected a local skill directory")
    if (root / "SKILL.md").exists():
        paths = [root / "SKILL.md"]
    else:
        paths = [
            p / "SKILL.md"
            for p in sorted(root.iterdir())
            if not p.name.startswith(".") and (linked(p) or p.is_dir())
        ]
    if not paths:
        raise ValueError("No skills found")
    return [inspect_skill(p) for p in paths]


TARGETS = {"codex": ".agents", "claude": ".claude"}


def registry() -> Path:
    from workkit_app.application import sessions as wk

    return wk.HOME / "deployments.sqlite"


def ledger() -> sqlite3.Connection:
    path = registry()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("""create table if not exists deployed(
        target text primary key, source text, sha text, revision integer,
        previous blob)""")
    return db


def file_key(path: Path) -> str:
    return hashlib.sha256(os.path.normcase(str(path.resolve())).encode()).hexdigest()


def ownership(dest: Path) -> tuple[str, str, int] | None:
    if not registry().is_file():
        return None
    uri = registry().resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        record: tuple[str, str, int] | None = db.execute(
            "select source,sha,revision from deployed where target=?", (file_key(dest),)
        ).fetchone()
        return record


def annotate(row: dict[str, Any], source: Path, dest: Path) -> None:
    record = ownership(dest)
    row["managed"] = bool(record)
    if not record:
        return
    original, sha, revision = record
    row["revision"] = revision
    row["source_changed"] = sha != row["sha256"]
    if not dest.exists():
        row["target_changed"] = True
        return
    row["target_changed"] = (
        dest.stat().st_size > 65536 or hashlib.sha256(dest.read_bytes()).hexdigest() != sha
    )
    if original != file_key(source):
        row["issues"] = ["different-source"]
    elif row["target_changed"]:
        row["issues"] = ["target-edited"]
    elif row["source_changed"]:
        row["status"] = "update-available"
        row["issues"] = ["explicit-update-required"]
        return
    if row["issues"]:
        row["status"] = "conflict"


def plan(root: Path, project: Path, host: str) -> list[dict[str, Any]]:
    if not project.is_dir() or linked(project):
        raise ValueError("Expected an existing project directory")
    rows = audit(root)
    for row in rows:
        source = Path(row["path"])
        if row["issues"]:
            row["status"] = "invalid"
            continue
        if any(p != source for p in source.parent.iterdir()):
            row["issues"].append("additional-files")
        base = project / TARGETS[host]
        dest = base / "skills" / row["name"] / "SKILL.md"
        row["destination"] = str(dest)
        for folder in (base, dest.parent.parent, dest.parent):
            if linked(folder) or (folder.exists() and not folder.is_dir()):
                row["issues"].append("unsafe-directory")
                break
        if row["issues"]:
            row["status"] = "blocked"
        elif linked(dest) or (dest.exists() and not dest.is_file()):
            row["status"] = "blocked"
            row["issues"].append("unsafe-target")
        elif not dest.exists():
            row["status"] = "create"
        elif dest.stat().st_size <= 65536 and dest.read_bytes() == source.read_bytes():
            row["status"] = "unchanged"
        else:
            row["status"] = "conflict"
            row["issues"].append("local-changes")
        if row["status"] != "blocked":
            annotate(row, source, dest)
    return rows


def apply(root: Path, project: Path, host: str) -> list[dict[str, Any]]:
    rows = plan(root, project, host)
    if any(row["issues"] for row in rows):
        return rows
    for row in rows:
        if row["status"] != "create":
            continue
        source = Path(row["path"])
        dest = Path(row["destination"])
        content = source.read_bytes()
        if hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise ValueError("Source changed, preview again")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if plan(source.parent, project, host) != [row]:
            raise ValueError("Plan changed, preview again")
        if not dest.resolve().is_relative_to(project.resolve()):
            raise ValueError("Destination outside project")
        with closing(ledger()) as db, db:
            db.execute("begin immediate")
            with dest.open("xb") as output:
                output.write(content)
            revision = row.get("revision", 0) + 1
            db.execute(
                "insert or replace into deployed values(?,?,?,?,null)",
                (file_key(dest), file_key(source), row["sha256"], revision),
            )
            row.update(status="created", managed=True, revision=revision)
    return rows


def change_copy(
    source_dir: Path, project: Path, host: str, revision: int, rollback: bool = False
) -> dict[str, Any]:
    rows = plan(source_dir, project, host)
    if len(rows) != 1 or not (source_dir / "SKILL.md").is_file():
        raise ValueError("Specify exactly one skill directory")
    row = rows[0]
    if not row.get("managed") or row.get("revision") != revision:
        raise ValueError("Unmanaged copy or stale revision")
    allowed = ("unchanged", "update-available") if rollback else ("update-available",)
    if row["status"] not in allowed:
        raise ValueError("No eligible change")
    dest = Path(row["destination"])
    source = Path(row["path"])
    key = file_key(dest)
    if not dest.resolve().is_relative_to(project.resolve()) or dest.stat().st_nlink != 1:
        raise ValueError("Unexpected target")
    with closing(ledger()) as db, db:
        db.execute("begin immediate")
        stored = db.execute(
            "select sha,previous from deployed where target=? and revision=? and source=?",
            (key, revision, file_key(source)),
        ).fetchone()
        if not stored:
            raise ValueError("Refresh the plan")
        digest, previous = stored
        old = dest.read_bytes()
        if hashlib.sha256(old).hexdigest() != digest:
            raise ValueError("Target edited")
        new = previous if rollback else source.read_bytes()
        if new is None:
            raise ValueError("No backup available")
        sha = hashlib.sha256(new).hexdigest()
        if not rollback and sha != row["sha256"]:
            raise ValueError("Source changed")
        if sha == digest:
            raise ValueError("No content change")
        # Commit the recovery copy before touching the project file.
        db.execute(
            "create table if not exists recovery(target text primary key,revision integer,content blob)"
        )
        db.execute("insert or replace into recovery values(?,?,?)", (key, revision, old))
        db.commit()
        db.execute("begin immediate")
        if plan(source_dir, project, host) != rows:
            raise ValueError("Plan changed")
        handle = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)
        temp = Path(handle.name)
        try:
            with handle as output:
                output.write(new)
                output.flush()
                os.fsync(output.fileno())
            if linked(dest) or dest.read_bytes() != old or file_key(dest) != key:
                raise ValueError("Destination changed")
            os.replace(temp, dest)
            db.execute(
                "update deployed set sha=?,revision=?,previous=? where target=?",
                (sha, revision + 1, old, key),
            )
            db.execute("delete from recovery where target=?", (key,))
        finally:
            temp.unlink(missing_ok=True)
    return dict(status="rolled-back" if rollback else "updated", revision=revision + 1, sha256=sha)


def resource_status(root: Path, reference: str) -> str | None:
    from urllib.parse import unquote

    text = unquote(reference.split("#", 1)[0].split("?", 1)[0]).replace("\\", "/")
    if not text or re.match(r"^(?:https?|mailto):", text, re.I):
        return None
    if text.startswith(("/", "~", "$")) or ":" in text or "\0" in text:
        return "nonportable-path"
    parts = Path(text).parts
    if ".." in parts:
        return "outside-skill"
    path = root
    for part in parts:
        path = path / part
        if linked(path):
            return "linked-resource"
    return "local-dependency" if path.is_file() else "missing-resource"


def quality(root: Path) -> Iterator[dict[str, Any]]:
    from collections import Counter

    rows = audit(root)
    names = Counter(r["name"] for r in rows if r["name"])
    for row in rows:
        file = Path(row["path"])
        warnings: list[dict[str, Any]] = []
        if names[row["name"]] > 1:
            warnings.append(dict(code="duplicate-name"))
        if not {"unreadable", "too-large"}.intersection(row["issues"]):
            lines = file.read_text(encoding="utf-8-sig").splitlines()
            if len(lines) >= 500:
                warnings.append(dict(code="long-instructions"))
            for line_no, line in enumerate(lines, 1):
                refs = re.findall(r"\]\(<?([^\s)>]+)", line)
                refs += re.findall(r"`((?:scripts|assets|references)/[^`]+)`", line)
                if re.search(r"(?:[A-Za-z]:[\\/]|/(?:Users|home)/|~/)", line):
                    warnings.append(dict(code="machine-specific", line=line_no))
                for ref in dict.fromkeys(refs):
                    try:
                        code = resource_status(file.parent, ref)
                    except (OSError, ValueError):
                        code = "invalid-path"
                    if code:
                        warnings.append(dict(code=code, line=line_no))
        yield dict(
            path=str(file),
            name=row["name"],
            issues=row["issues"],
            warnings=warnings[:100],
            warning_count=len(warnings),
        )


def compare_hosts(source: Path, project: Path) -> dict[str, Any]:
    from collections import Counter

    advice = {
        "create": "apply",
        "unchanged": "none",
        "conflict": "review-local",
        "blocked": "review-paths",
        "invalid": "audit",
        "update-available": "update-copy",
    }
    items: dict[str, dict[str, Any]] = {}
    counts = {}
    for host in TARGETS:
        rows = plan(source, project, host)
        counts[host] = dict(Counter(row["status"] for row in rows))
        for row in rows:
            item = items.setdefault(
                row["path"],
                dict(name=row["name"], path=row["path"], sha256=row["sha256"], hosts={}),
            )
            if item["sha256"] != row["sha256"]:
                raise ValueError("Source changed during comparison")
            item["hosts"][host] = dict(
                status=row["status"],
                issues=row["issues"],
                action=advice[row["status"]],
                revision=row.get("revision"),
            )
    if any(len(row["hosts"]) != len(TARGETS) for row in items.values()):
        raise ValueError("Skill inventory changed")
    return dict(counts=counts, skills=list(items.values()))
