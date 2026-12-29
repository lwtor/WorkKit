"""WorkKit P1. Only the explicit outbox crosses the network."""

import hashlib
import json
import re
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from typing import Protocol

import keyring
from cryptography.fernet import Fernet

from workkit_app.application import capabilities, synthesis
from workkit_app.application import sessions as wk
from workkit_app.infrastructure import upgrade
from workkit_app.infrastructure.github import FILE, Remote, gh
from workkit_app.paths import ROOT


class BlobStore(Protocol):
    id: str

    def read(self) -> tuple[str, bytes]: ...
    def put(self, sha: str | None, blob: bytes) -> None: ...


KEYSPACE = "WorkKit.v1"


def cfg(db, key):
    row = db.execute("select value from sync_config where key=?", (key,)).fetchone()
    return row[0] if row else None


def setcfg(db, k, v):
    db.execute("insert or replace into sync_config values(?,?)", (k, str(v)))


def encode(items, box, vault):
    payload = {"version": 1, "vault": vault, "events": items}
    blob = box.encrypt(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
    if len(blob) > 950000:
        raise OverflowError("Archive required; local queue preserved")
    return blob


def decode(blob, box, vault):
    data = json.loads(box.decrypt(blob))
    if data.get("version") != 1 or data.get("vault") != vault:
        raise ValueError("Unrecognized vault or schema")
    return validate_events(data["events"])


def validate_events(events):
    items = {}
    for v in events:
        if (
            set(v) != {"v", "id", "name", "kind", "body", "parents"}
            or v["v"] != 1
            or not re.fullmatch("[0-9a-f]{32}", v["id"])
            or v["id"] in items
            or not re.fullmatch(r"[\w.-]{1,40}", v["name"])
            or v["kind"] not in ("共享偏好", "共享交接", "取消共享")
            or not isinstance(v["body"], str)
            or len(v["body"]) > 300
            or not isinstance(v["parents"], list)
            or any(x not in items or items[x]["name"] != v["name"] for x in v["parents"])
        ):
            raise ValueError("Invalid entry")
        items[v["id"]] = v
    return items


def segment_pack(items, box, vault, target=500000):
    """Offline exercise only. Preserve ordering across segment boundaries."""
    chunks = []
    group = []
    size = 0

    def flush():
        doc = dict(version=2, vault=vault, index=len(chunks), events=group)
        blob = box.encrypt(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode())
        if len(blob) > 950000:
            raise OverflowError("Segment exceeds capacity")
        chunks.append(blob)

    for event in items:
        length = len(json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode()) + 1
        if group and size + length > target:
            flush()
            group = []
            size = 0
        group.append(event)
        size += length
    if group:
        flush()
    manifest = dict(
        version=2,
        vault=vault,
        count=len(items),
        parts=[hashlib.sha256(part).hexdigest() for part in chunks],
    )
    return box.encrypt(json.dumps(manifest).encode()), chunks


def segment_restore(index, chunks, box, vault):
    manifest = json.loads(box.decrypt(index))
    if (
        manifest.get("version") != 2
        or manifest.get("vault") != vault
        or manifest.get("parts") != [hashlib.sha256(part).hexdigest() for part in chunks]
    ):
        raise ValueError("Incomplete or inconsistent archive")
    events = []
    for number, blob in enumerate(chunks):
        part = json.loads(box.decrypt(blob))
        if part["version"] != 2 or part["vault"] != vault or part["index"] != number:
            raise ValueError("Unexpected segment")
        events.extend(part["events"])
    if len(events) != manifest["count"]:
        raise ValueError("Incorrect event count")
    return validate_events(events)


def archive_check(db):
    items = [json.loads(doc) for (doc,) in db.execute("select doc from sync_events order by rowid")]
    box = Fernet(Fernet.generate_key())
    vault = cfg(db, "rid") or "offline"
    index, parts = segment_pack(items, box, vault)
    result = segment_restore(index, parts, box, vault)
    if list(result.values()) != items:
        raise ValueError("Round trip failed")
    return dict(
        events=len(items),
        segments=len(parts),
        index_bytes=len(index),
        largest_segment=max(map(len, parts), default=0),
        verified=True,
        live_format=1,
    )


def sync(db: sqlite3.Connection, remote: BlobStore, box: Fernet) -> None:
    if cfg(db, "rid") != remote.id:
        raise PermissionError("Wrong private repository")
    for attempt in range(4):
        sha, blob = remote.read()
        items = decode(blob, box, remote.id)
        pending = []
        for uid, doc, sent in db.execute("select eid,doc,sent from sync_events order by rowid"):
            obj = json.loads(doc)
            if uid in items:
                if items[uid] != obj:
                    raise ValueError("Entry modified")
            elif sent:
                raise ValueError("Remote history truncated")
            else:
                pending.append(obj)
        if pending:
            combined = list(items.values()) + pending
            packed = encode(combined, box, remote.id)
            items = decode(packed, box, remote.id)
            try:
                remote.put(sha, packed)
            except FileExistsError:
                time.sleep(0.25 * (attempt + 1))
                continue
        with db:
            db.executemany(
                "insert into sync_events values(?,?,?,1) on conflict(eid) do update set sent=1",
                ((x["id"], x["name"], json.dumps(x, ensure_ascii=False)) for x in items.values()),
            )
            setcfg(db, "success", int(time.time()))
            setcfg(db, "error", "")
        return
    raise RuntimeError("Busy remote, local queue retained")


def identity(remote):
    backend = keyring.get_keyring()
    if not type(backend).__module__.startswith(
        ("keyring.backends.Windows", "keyring.backends.macOS")
    ):
        raise RuntimeError("Windows Credential Manager or macOS Keychain required")
    return KEYSPACE, remote.id


KEY_FILE = "keys/vault.key"


def vault_key(remote, create=False):
    """Never silently replace an existing key or initialize during a read."""
    remote.select_file(KEY_FILE)
    try:
        try:
            raw = remote.read()[1]
        except FileNotFoundError:
            if not create:
                raise RuntimeError(
                    "Missing keys/vault.key; run publish-key on a paired device"
                ) from None
            raw = Fernet.generate_key()
            remote.put(None, raw)
            if remote.read()[1] != raw:
                raise RuntimeError("Vault key changed during setup")
        Fernet(raw)
        return raw
    finally:
        remote.select_file(FILE)


def cache_key(remote, raw):
    service, user = identity(remote)
    key = raw.decode("ascii")
    if keyring.get_password(service, user) != key:
        keyring.set_password(service, user, key)
        if keyring.get_password(service, user) != key:
            raise RuntimeError("Key storage failed")


def publish_key(remote):
    key = keyring.get_password(*identity(remote))
    if not key:
        raise RuntimeError("No cached key")
    raw = key.encode("ascii")
    decode(remote.read()[1], Fernet(raw), remote.id)
    remote.select_file(KEY_FILE)
    try:
        try:
            existing = remote.read()[1]
        except FileNotFoundError:
            remote.put(None, raw)
            existing = remote.read()[1]
        if existing != raw:
            raise RuntimeError("Existing vault key differs")
    finally:
        remote.select_file(FILE)


def connect(db, repo, mode):
    remote = Remote(repo, cfg(db, "rid"))
    if mode == "create":
        if cfg(db, "vault"):
            raise RuntimeError("Already paired")
        try:
            remote.read()
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError("Vault exists, use join")
        raw = vault_key(remote, create=True)
        remote.put(None, encode([], Fernet(raw), remote.id))
    else:
        raw = vault_key(remote)
    box = Fernet(raw)
    decode(remote.read()[1], box, remote.id)
    cache_key(remote, raw)
    with db:
        setcfg(db, "vault", repo)
        setcfg(db, "rid", remote.id)
    sync(db, remote, box)


def sync_briefs(db, remote, box):
    """One encrypted snapshot per explicitly linked alias, independent of the v1 event log."""
    for scope, alias in db.execute("select scope,alias from projects").fetchall():
        key = synthesis.CHANNEL + scope
        raw = synthesis.get(db, key)
        if not raw:
            continue
        state = json.loads(raw)
        name = synthesis.digest("project:" + alias)
        if name != state["name"]:
            continue
        remote.select_file("workkit-project-" + name + ".enc")
        try:
            sha, blob = remote.read()
        except FileNotFoundError:
            if state["base"]:
                # A reset vault must not silently republish a previous workspace.
                state.pop("pending", None)
                state["status"] = synthesis.MISSING
                with db:
                    db.execute(
                        "update sync_config set value=? where key=? and value=?",
                        (json.dumps(state, ensure_ascii=False), key, raw),
                    )
                continue
            sha, items = None, []
        else:
            payload = json.loads(box.decrypt(blob))
            if (payload.get("vault"), payload.get("name"), payload.get("v")) != (
                remote.id,
                name,
                1,
            ):
                raise ValueError("Wrong project")
            items = payload["items"]
            if (
                not isinstance(items, list)
                or len(items) > 4
                or any(
                    not isinstance(x, dict)
                    or set(x) != {"title", "body", "check"}
                    or not all(
                        isinstance(v, str)
                        and v.isprintable()
                        and 0 < len(v) <= 220
                        and not synthesis.SECRET.search(v)
                        and not synthesis.PRIVATE.search(v)
                        and not synthesis.UNSAFE.search(v)
                        for v in x.values()
                    )
                    for x in items
                )
            ):
                raise ValueError("Invalid project")
        status = "已同步" if items else "远端无共识"
        if sha != state["base"]:
            state["own"] = False
        if "pending" in state:
            pending = state["pending"]
            if pending and pending != synthesis.public(synthesis.local(db, scope)):
                status = "依据变化，请重新整合并共享"
                del state["pending"]
            elif sha != state["base"] and items != pending and (items or state["base"]):
                status = "版本冲突"
                del state["pending"]
            else:
                if items != pending:
                    content = dict(v=1, vault=remote.id, name=name, items=pending)
                    encrypted = box.encrypt(json.dumps(content, ensure_ascii=False).encode())
                    remote.put(sha, encrypted)
                    sha, written = remote.read()
                    if written != encrypted:
                        raise FileExistsError("Concurrent change")
                items = state.pop("pending")
                state["own"] = bool(items)
                status = "已同步" if items else "已撤销"
        elif state.get("status") == "版本冲突":
            status = "版本冲突"
        state.update(items=items, base=sha, status=status)
        with db:
            db.execute(
                "update sync_config set value=? where key=? and value=?",
                (json.dumps(state, ensure_ascii=False), key, raw),
            )


def tick(db):
    repo = cfg(db, "vault")
    if not repo:
        raise ValueError("Pair a private repository first")
    remote = Remote(repo, cfg(db, "rid"))
    raw = vault_key(remote)
    box = Fernet(raw)
    sync(db, remote, box)
    cache_key(remote, raw)
    sync_briefs(db, remote, box)
    remote.select_file(capabilities.FILE)
    capabilities.reconcile(db, wk.HOME, remote, box)


def inspect_health(db):
    issues = []
    missing = [f for f in upgrade.FILES if not (upgrade.ROOT / f).is_file()]
    if missing:
        issues.append("runtime_files_missing")
    result = dict(
        version=upgrade.VERSION,
        missing=missing,
        issues=issues,
        installed=(upgrade.ROOT / "updater.json").is_file(),
    )
    if db is None:
        issues.append("database_missing")
        return result
    if db.execute("pragma quick_check(1)").fetchone()[0] != "ok":
        issues.append("database_integrity")
        return result
    pending = db.execute("select count(*) from sync_events where sent=0").fetchone()[0]
    result.update(
        pending=pending,
        paired=bool(cfg(db, "vault") and cfg(db, "rid")),
        paused=cfg(db, "sync_pause") == "1",
    )
    if cfg(db, "error"):
        issues.append("last_sync_failed")
    if cfg(db, "update_error"):
        issues.append("last_update_failed")
    if pending and result["paused"]:
        issues.append("paused_with_pending")
    if db.execute("select 1 from sqlite_master where type='table' and name='library'").fetchone():
        result["library_conflicts"] = db.execute(
            "select count(*) from library where conflict is not null"
        ).fetchone()[0]
        if result["library_conflicts"]:
            issues.append("library_conflicts")
    items = [json.loads(doc) for (doc,) in db.execute("select doc from sync_events order by rowid")]
    result["events"] = len(items)
    try:
        # Generate a throwaway key solely to measure the wire size. Never access the keychain.
        blob = encode(items, Fernet(Fernet.generate_key()), cfg(db, "rid") or "")
        result["local_archive_bytes"] = len(blob)
        if len(blob) >= 760000:
            issues.append("archive_above_80_percent")
    except OverflowError:
        issues.append("archive_over_limit")
    return result


def latest_health(db):
    try:
        value = json.loads(cfg(db, "health_snapshot") or "null")
        if (
            isinstance(value, dict)
            and type(value.get("checked")) is int
            and isinstance(value.get("issues"), list)
        ):
            return value
    except ValueError:
        pass
    return None


def heartbeat(db, now=None):
    now = int(time.time()) if now is None else now
    prev = latest_health(db)
    if prev and 0 <= now - prev["checked"] < 3600:
        if bool(cfg(db, "error")) == ("last_sync_failed" in prev["issues"]):
            return prev
    try:
        report = inspect_health(db)
    except (sqlite3.Error, ValueError, OSError):
        report = {"issues": ["database_unreadable"]}
    report["checked"] = now
    with db:
        setcfg(db, "health_snapshot", json.dumps(report))
    return report


def doctor():
    path = wk.HOME / "state.sqlite"
    try:
        if path.is_file():
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                report = inspect_health(db)
        else:
            report = inspect_health(None)
    except (sqlite3.Error, ValueError, OSError):
        report = dict(issues=["database_unreadable"])
    print(json.dumps(report, indent=2))
    return int(bool(report["issues"]))


def status(db):
    conflicts = [
        name
        for (name,) in db.execute("select distinct name from sync_events")
        if len(wk.heads(db, name)) > 1
    ]
    capabilities.setup(db)
    update_path = ROOT / "updater.json"
    state = json.loads(update_path.read_text(encoding="utf8")) if update_path.exists() else {}
    print(
        json.dumps(
            dict(
                version=upgrade.VERSION,
                auto_update=bool(state and not state.get("paused")),
                last_update_check=state.get("checked"),
                update_error=cfg(db, "update_error"),
                capability_conflicts=db.execute(
                    "select count(*) from library where conflict is not null"
                ).fetchone()[0],
                repository=cfg(db, "vault"),
                last_success_unix=cfg(db, "success"),
                pending=db.execute("select count(*) from sync_events where sent=0").fetchone()[0],
                conflicts=conflicts,
                last_error=cfg(db, "error"),
            ),
            ensure_ascii=False,
        )
    )


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "restore-release":
        from workkit_app.infrastructure.release_identity import resolve_safe

        try:
            print(resolve_safe()[1])
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0
    if cmd == "archive-check":
        path = wk.HOME / "state.sqlite"
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            print(json.dumps(archive_check(db)))
        return
    if cmd == "doctor":
        raise SystemExit(doctor())
    if cmd == "selftest":
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            wk.HOME = Path(tmp)
            test = wk.open_db()
            capabilities.setup(test)
            wk.handle(
                test,
                dict(
                    hook_event_name="UserPromptSubmit", session_id="smoke", prompt="你好", cwd=tmp
                ),
            )
            test.close()
        return
    db = wk.open_db()
    if cmd in ("share", "library", "unshare", "resolve", "detach"):
        return capabilities.command(db, sys.argv[1:], wk.HOME)
    if cmd in ("pause", "resume", "rollback"):
        return upgrade.control(cmd)
    if cmd == "update":
        print(upgrade.check_latest(gh, True))
        with db:
            setcfg(db, "update_error", "")
        return
    if cmd == "status":
        return status(db)
    if cmd == "review":
        for (name,) in db.execute("select distinct name from sync_events"):
            for v in wk.heads(db, name):
                print(json.dumps(v, ensure_ascii=False))
        return
    if cmd == "publish-key":
        publish_key(Remote(cfg(db, "vault"), cfg(db, "rid")))
        return
    if cmd in ("create", "join"):
        connect(db, sys.argv[2], cmd)
    elif cmd in ("sync", "worker"):
        if cmd == "worker":
            try:
                result = upgrade.check_latest(gh)
                if result != "scheduled":
                    with db:
                        setcfg(db, "update_error", "")
            except Exception as exc:
                with db:
                    setcfg(db, "update_error", type(exc).__name__)
        try:
            if cmd == "worker":
                from workkit_app.application.projects import refresh_bindings
                from workkit_app.paths import codex_home

                try:
                    refresh_bindings(db, codex_home())
                except (OSError, sqlite3.Error, ValueError):
                    print("WorkKit: local project index unavailable", file=sys.stderr)
            if cmd == "worker":
                from workkit_app.application import learning

                try:
                    learning.process(db, codex_home(), "worker")
                except Exception:
                    print("WorkKit: learning queue unavailable", file=sys.stderr)
            if cmd == "worker" and cfg(db, "sync_pause") == "1":
                return
            tick(db)
        except Exception as exc:
            with db:
                setcfg(db, "error", type(exc).__name__)
            raise
        finally:
            try:
                heartbeat(db)
            except sqlite3.Error:
                print("WorkKit: local health snapshot unavailable", file=sys.stderr)
    else:
        raise ValueError("Use create, join, publish-key, sync, review or status")
    if cmd != "worker":
        status(db)
