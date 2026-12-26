"""WorkKit P1. Only the explicit outbox crosses the network."""

import base64
import getpass
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import keyring
from cryptography.fernet import Fernet

from workkit_app.application import capabilities
from workkit_app.application import sessions as wk
from workkit_app.infrastructure import upgrade
from workkit_app.paths import ROOT

FILE = "workkit-v1.enc"
KEYSPACE = "WorkKit.v1"


def cfg(db, key):
    row = db.execute("select value from sync_config where key=?", (key,)).fetchone()
    return row[0] if row else None


def setcfg(db, k, v):
    db.execute("insert or replace into sync_config values(?,?)", (k, str(v)))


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
            message="Sync encrypted WorkKit data",
            content=base64.b64encode(blob).decode(),
            branch=self.branch,
        )
        if sha:
            body["sha"] = sha
        gh(self.path, "-X", "PUT", body=body)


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


def sync(db, remote, box):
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


def connect(db, repo, mode):
    remote = Remote(repo, cfg(db, "rid"))
    service, user = identity(remote)
    key = keyring.get_password(service, user)
    if mode == "create":
        if cfg(db, "vault"):
            raise RuntimeError("Already paired")
        try:
            remote.read()
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError("Vault exists, use join")
        key = key or Fernet.generate_key().decode()
        keyring.set_password(service, user, key)
        if keyring.get_password(service, user) != key:
            raise RuntimeError("Key storage failed")
        remote.put(None, encode([], Fernet(key.encode()), remote.id))
    else:
        if not key:
            if not sys.stdin.isatty():
                raise RuntimeError("Join from an interactive terminal")
            key = getpass.getpass("Recovery code (hidden, never paste in chat): ").strip()
        decode(remote.read()[1], Fernet(key.encode()), remote.id)
        keyring.set_password(service, user, key)
    with db:
        setcfg(db, "vault", repo)
        setcfg(db, "rid", remote.id)
    sync(db, remote, Fernet(key.encode()))


def tick(db):
    repo = cfg(db, "vault")
    if not repo:
        raise ValueError("Pair a private repository first")
    remote = Remote(repo, cfg(db, "rid"))
    key = keyring.get_password(*identity(remote))
    if not key:
        raise RuntimeError("No key for this device")
    box = Fernet(key.encode())
    sync(db, remote, box)
    remote.path = remote.path.removesuffix(FILE) + capabilities.FILE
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
    if cmd == "recovery":
        if not sys.stdout.isatty():
            raise RuntimeError("Local interactive terminal only")
        print(keyring.get_password(*identity(Remote(cfg(db, "vault"), cfg(db, "rid")))))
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
        if cmd == "worker":
            try:
                heartbeat(db)
            except sqlite3.Error:
                print("WorkKit: local health snapshot unavailable", file=sys.stderr)
        if cmd == "worker" and cfg(db, "sync_pause") == "1":
            return
        try:
            tick(db)
        except Exception as exc:
            with db:
                setcfg(db, "error", type(exc).__name__)
            raise
    else:
        raise ValueError("Use create, join, recovery, sync, review or status")
    if cmd != "worker":
        status(db)
