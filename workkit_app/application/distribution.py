"""Revision-bound plans for managed project skills."""

import hashlib
import json
import os
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory
from typing import Any

from workkit_app.application.packages import load, read_package, validate_name
from workkit_app.application.skill_files import TARGETS
from workkit_app.infrastructure.files import linked_path


def deploy(
    db: Connection, project: Path, host: str, name: str, revision: str, confirm: str | None = None
) -> dict[str, Any]:
    validate_name(name)
    relative = Path(TARGETS[host]) / "skills" / name
    if not project.is_dir() or linked_path(project, relative):
        raise ValueError("Unsafe project path")
    base = project.resolve()
    target = base / relative
    key = os.path.normcase(str(target))
    row = db.execute("select current,previous from deployments where target=?", (key,)).fetchone()
    current, previous = row or (None, None)
    if target.exists() and not current:
        raise ValueError("Unmanaged target; refusing replacement")
    before = read_package(target) if target.exists() else None
    if (before.revision if before else None) != current:
        raise ValueError("Local changes or missing target; reconcile first")
    if revision == "previous":
        if not previous:
            raise ValueError("No previous revision")
        revision = previous
    if revision == "off" and not current:
        raise ValueError("No active package")
    after = None if revision == "off" else load(db, name, revision)
    old = before.manifest() if before else {}
    new = after.manifest() if after else {}
    changes = {
        p: ("added" if p not in old else "removed" if p not in new else "modified")
        for p in sorted(old.keys() | new.keys())
        if old.get(p) != new.get(p)
    }
    plan = dict(
        name=name,
        host=host,
        target=str(target),
        current=current,
        revision=revision,
        changes=changes,
        executable=after.executable if after else [],
    )
    token = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    if confirm is None:
        return dict(plan, confirm=token)
    if confirm != token:
        raise ValueError("Preview changed; review again")
    if not changes:
        return dict(plan, status="unchanged")
    with TemporaryDirectory(dir=base, prefix=".workkit-stage-") as stage:
        staged = Path(stage) / name
        if after:
            after.write(staged)
            if read_package(staged).revision != revision:
                raise ValueError("Staged package mismatch")
        target.parent.mkdir(parents=True, exist_ok=True)
        if (
            linked_path(base, relative)
            or (read_package(target) if target.exists() else None) != before
        ):
            raise ValueError("Target changed during staging")
        # Retain the old tree outside the temporary directory until commit succeeds.
        import uuid

        backup = base / (".workkit-previous-" + uuid.uuid4().hex)
        if before:
            target.rename(backup)
        installed = False
        try:
            if after:
                staged.rename(target)
                installed = True
            db.execute(
                "insert or replace into deployments values(?,?,?,?)",
                (key, name, after.revision if after else None, current),
            )
            db.commit()
        except BaseException:
            if installed:
                target.rename(staged)
            if before:
                backup.rename(target)
            raise
        if before:
            backup.rename(Path(stage) / "previous")
    return dict(plan, status="installed" if after else "disabled")
