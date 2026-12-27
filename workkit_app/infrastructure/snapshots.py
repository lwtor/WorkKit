"""Local backup and isolated recovery rehearsal."""

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing, suppress
from pathlib import Path
from typing import Any, TypedDict

from workkit_app.infrastructure.catalog import inspect_catalog
from workkit_app.infrastructure.files import linked
from workkit_app.infrastructure.migrations import migrate, version

DATABASES = ("state.sqlite", "deployments.sqlite", "packages.sqlite")


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


BUSY_SECONDS = 3.0


def copy_database(source: sqlite3.Connection, dest: sqlite3.Connection) -> None:
    """Bound retries when a writer keeps the source locked."""
    progress_at = time.monotonic()

    def progress(status: int, remaining: int, total: int) -> None:
        nonlocal progress_at
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            if time.monotonic() - progress_at >= BUSY_SECONDS:
                raise TimeoutError("Database busy. Pause writers and retry the backup.")
        else:
            progress_at = time.monotonic()

    source.backup(dest, pages=256, progress=progress, sleep=0.05)


def publish(stage: Path, target: Path, names: list[str]) -> None:
    """Publish verified files exclusively. Roll back only entries we created."""
    target.mkdir(mode=0o700)
    created: dict[Path, os.stat_result] = {}
    try:
        for name in names:
            src = stage / name
            out = target / name
            try:
                os.link(src, out)
            except FileExistsError:
                raise
            except OSError:
                # Some removable filesystems do not support hard links.
                with src.open("rb") as reader, out.open("xb") as writer:
                    created[out] = os.fstat(writer.fileno())
                    shutil.copyfileobj(reader, writer)
                if checksum(src) != checksum(out):
                    raise ValueError("Published copy differs")
            else:
                created[out] = src.stat()
    except BaseException:
        for path, identity in created.items():
            with suppress(OSError):
                if os.path.samestat(path.lstat(), identity):
                    path.unlink()
        with suppress(OSError):
            target.rmdir()
        raise


def snapshot(source: Path, dest: Path) -> dict[str, Any]:
    if linked(source) or not source.is_file():
        raise ValueError("Expected a local database")
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        temp = Path(scratch) / "snapshot.sqlite"
        with closing(
            sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)
        ) as src:
            with closing(sqlite3.connect(temp)) as out:
                copy_database(src, out)
                if out.execute("pragma journal_mode=delete").fetchone() != ("delete",):
                    raise ValueError("Cannot finalize backup journal")
                if out.execute("pragma integrity_check(1)").fetchone() != ("ok",):
                    raise ValueError("Database integrity check failed")
        with temp.open("rb") as reader, dest.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
    return dict(bytes=dest.stat().st_size, sha256=checksum(dest))


class SourceSize(TypedDict):
    name: str
    bytes: int
    wal: int


def backup_plan(home: Path, folder: Path | None = None) -> dict[str, Any]:
    """Inspect filenames and sizes only. Never initialize a missing workspace."""
    files: list[SourceSize] = []
    blockers = []
    if linked(home):
        blockers.append("linked-workspace")
    else:
        for name in DATABASES:
            source = home / name
            journal = home / (name + "-wal")
            if any(linked(home / (name + suffix)) for suffix in ("", "-wal", "-shm", "-journal")):
                blockers.append("linked:" + name)
            elif source.is_file():
                files.append(
                    SourceSize(
                        name=name,
                        bytes=source.stat().st_size,
                        wal=journal.stat().st_size if journal.is_file() else 0,
                    )
                )
            elif source.exists() or name == "state.sqlite":
                blockers.append("not-a-file:" + name)
    estimate = sum(f["bytes"] + f["wal"] for f in files)
    if folder is not None:
        if folder.exists() or linked(folder):
            blockers.append("destination-exists")
        if not folder.parent.is_dir():
            blockers.append("parent-missing")
        if folder.resolve().is_relative_to(home.resolve()):
            blockers.append("inside-workspace")
    return dict(files=files, estimated_bytes=estimate, encrypted=False, blockers=blockers)


def backup(home: Path, folder: Path) -> dict[str, Any]:
    plan = backup_plan(home, folder)
    if plan["blockers"]:
        raise ValueError("Backup unavailable: " + ", ".join(plan["blockers"]))
    with tempfile.TemporaryDirectory(dir=folder.parent) as scratch:
        stage = Path(scratch)
        files = {}
        for entry in plan["files"]:
            name = entry["name"]
            files[name] = snapshot(home / name, stage / name)
        manifest = dict(format=1, files=files)
        with (stage / "manifest.json").open("x", encoding="utf8") as stream:
            json.dump(manifest, stream, indent=2)
        publish(stage, folder, [*files, "manifest.json"])
    return manifest


def verify_backup(folder: Path) -> dict[str, Any]:
    path = folder / "manifest.json"
    if linked(folder) or linked(path) or not path.is_file() or path.stat().st_size > 4096:
        raise ValueError("Missing or invalid backup manifest")
    doc = json.loads(path.read_bytes())
    if (
        not isinstance(doc, dict)
        or doc.get("format") != 1
        or not isinstance(doc.get("files"), dict)
    ):
        raise ValueError("Invalid backup format")
    files = doc["files"]
    if "state.sqlite" not in files or set(files) - set(DATABASES):
        raise ValueError("Unexpected backup inventory")
    if {p.name for p in folder.iterdir()} != set(files) | {"manifest.json"}:
        raise ValueError("Unexpected directory contents")
    for name, meta in files.items():
        source = folder / name
        if (
            linked(source)
            or not source.is_file()
            or meta != dict(bytes=source.stat().st_size, sha256=checksum(source))
        ):
            raise ValueError("Backup mismatch: " + name)
    return doc


def check_migration(source: sqlite3.Connection) -> dict[str, int]:
    """Open a disposable copy with the current schema without changing the restored bytes."""
    with closing(sqlite3.connect("")) as trial:
        trial.execute("pragma trusted_schema=off")
        source.backup(trial)
        previous = version(trial)
        try:
            migrate(trial)
        except RuntimeError as exc:
            raise ValueError("Unsupported backup schema") from exc
        trial.execute("select ref,since,hits,last_used from preference_usage limit 0")
        trial.execute("select ref,body,saved from preference_history limit 0")
        trial.execute("select key,category,tags,favorite,revision from skill_profiles limit 0")
        trial.execute("select scope,task from task_index limit 0")
        if trial.execute("pragma integrity_check(1)").fetchone() != ("ok",):
            raise ValueError("Integrity check after migration failed")
        return dict(original=previous, current=version(trial))


def rehearse(source: Path, target: Path | None, home: Path) -> dict[str, Any]:
    manifest = verify_backup(source)
    if target is not None:
        for protected in (source, home):
            if target.resolve().is_relative_to(protected.resolve()):
                raise ValueError("Use a separate new rehearsal directory")
        if target.exists() or linked(target):
            raise FileExistsError("Choose a new rehearsal directory")
    schema = {}
    summary = {}
    with tempfile.TemporaryDirectory(dir=target.parent if target else None) as tmp:
        stage = Path(tmp)
        for name, meta in manifest["files"].items():
            path = stage / name
            with (source / name).open("rb") as reader, path.open("xb") as writer:
                shutil.copyfileobj(reader, writer)
            if checksum(path) != meta["sha256"]:
                raise ValueError("Source changed during recovery")
            uri = path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                db.execute("pragma trusted_schema=off")
                if db.execute("pragma integrity_check(1)").fetchone() != ("ok",):
                    raise ValueError("Integrity check failed")
                if name == "state.sqlite":
                    schema = check_migration(db)
                    summary["events"] = db.execute("select count(*) from events").fetchone()[0]
                    summary["tasks"] = db.execute("select count(*) from tasks").fetchone()[0]
                    summary["task_notes"] = db.execute("""select count(*) from events e
                        join tasks t on t.scope=e.scope and t.task=e.sid where e.kind!='pref'""").fetchone()[0]
                elif name == "packages.sqlite":
                    summary.update(inspect_catalog(db))
                else:
                    summary["managed"] = db.execute("select count(*) from deployed").fetchone()[0]
        result = dict(verified=True, counts=summary, schema=schema, check_only=target is None)
        if target is None:
            return result
        publish(stage, target, list(manifest["files"]))
    return result


def daily_backup(home: Path, parent: Path, keep: int = 7) -> dict[str, Any]:
    """One verified copy per local calendar day; recommend, never remove, older copies."""
    from datetime import date

    if (
        not 1 <= keep <= 3650
        or linked(parent)
        or not parent.is_dir()
        or parent.resolve().is_relative_to(home.resolve())
    ):
        raise ValueError("Choose a private directory outside WorkKit and keep 1 to 3650 days")
    today = date.today()
    identity = hashlib.sha256(os.fsencode(os.path.normcase(str(home.resolve())))).hexdigest()[:16]
    prefix = f"workkit-{identity}-"
    target = parent / (prefix + today.isoformat())
    created = not target.exists()
    if created:
        backup(home, target)
    report = rehearse(target, None, home)
    review = []
    for entry in parent.glob(prefix + "????-??-??"):
        if linked(entry) or not entry.is_dir():
            continue
        try:
            day = date.fromisoformat(entry.name[len(prefix) :])
            if (today - day).days < keep:
                continue
            verify_backup(entry)
        except (OSError, ValueError):
            continue
        review.append(entry.name)
    return dict(
        created=created, folder=target.name, verified=report["verified"], review=sorted(review)
    )
