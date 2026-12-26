"""Explicit portable Markdown capabilities. No scripts or recursive uploads."""

import hashlib
import json
import os
import platform
import re
import tempfile
import time
import unicodedata
import uuid
from pathlib import Path

FILE = "workkit-capabilities-v1.enc"
TYPES = {"skill": "skills", "rule": "rules", "workflow": "workflows"}


def checked(key):
    kind, sep, name = key.partition("/")
    if (
        not sep
        or kind not in TYPES
        or not re.fullmatch(r"[\w-]{1,48}", name)
        or name != unicodedata.normalize("NFC", name).lower()
        or re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", name)
    ):
        raise ValueError("Use a portable lowercase name: skill/name, rule/name or workflow/name")
    return kind, name


def location(home, key):
    kind, name = checked(key)
    root = home / "shared"
    path = (
        root / TYPES[kind] / name / "SKILL.md"
        if kind == "skill"
        else root / TYPES[kind] / (name + ".md")
    )
    for p in (root, path.parent.parent, path.parent, path):
        if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
            raise ValueError("Link in shared path")
    if not path.resolve().is_relative_to(home.resolve()):
        raise ValueError("Outside shared library")
    return path


def valid(text):
    if text is None:
        return
    if not isinstance(text, str) or not text.strip() or len(text.encode()) > 65536 or "\0" in text:
        raise ValueError("Expected non-empty UTF-8 Markdown up to 64 KiB")
    if re.search(
        r"(?im)BEGIN .*PRIVATE KEY|(?:api[_-]?key|password|token|secret)\s*[:=]\s*[^\s]{6,}|(?:gh[pousr]_|sk-)[\w-]{12,}|[a-z]:[\\/]|/(?:Users|home)/",
        text,
    ):
        raise ValueError("Possible credential or machine-specific path, edit before sharing")


def read(path):
    if not path.exists():
        return None
    if path.stat().st_size > 65536:
        raise ValueError("File too large")
    body = path.read_text(encoding="utf-8-sig")
    valid(body)
    return body


def write(path, body):
    if body is None:
        path.unlink(missing_ok=True)
        return
    valid(body)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(body.encode())
    os.replace(f.name, path)


def setup(db):
    db.execute(
        "create table if not exists library(name text primary key, rev text, body text, conflict text, remove_local integer default 0)"
    )
    db.execute(
        "create table if not exists library_meta(id integer primary key, generation integer)"
    )
    db.execute("create table if not exists sources(name text primary key,path text,last_hash text)")
    db.commit()


def command(db, args, home):
    setup(db)
    op = args[0]
    if op == "library":
        for name, rev, body, conflict, remove in db.execute("select * from library order by name"):
            state = (
                "conflict"
                if conflict
                else "pending"
                if remove or not rev or read(location(home, name)) != body
                else "removed"
                if body is None
                else "synced"
            )
            print(name, state)
        return
    key = args[1]
    path = location(home, key)
    row = db.execute("select * from library where name=?", (key,)).fetchone()
    if op == "share":
        src = Path(args[2]).expanduser()
        if src.is_dir() and key.startswith("skill/"):
            src = src / "SKILL.md"
        if src.is_symlink() or src.suffix.lower() != ".md":
            raise ValueError("Select one Markdown file")
        text = read(src)
        if text is None:
            raise FileNotFoundError(src)
        if row and row[3]:
            raise ValueError("Resolve conflict first")
        if path.exists() and read(path) != text:
            raise FileExistsError("Edit the shared copy directly")
        write(path, text)
        with db:
            db.execute("insert or ignore into library(name) values(?)", (key,))
            db.execute("update library set remove_local=0 where name=?", (key,))
            if "--follow" in args[3:]:
                db.execute(
                    "insert or replace into sources values(?,?,?)",
                    (key, str(src.resolve()), fingerprint(text)),
                )
        print("Shared working copy:", path)
        return
    if not row:
        raise KeyError("Unknown library entry")
    if op in ("unshare", "detach"):
        with db:
            db.execute("delete from sources where name=?", (key,))
        if op == "detach":
            return
    if op == "unshare":
        if row[3]:
            raise ValueError("Resolve conflict first")
        backup(home, key, read(path))
        with db:
            db.execute("update library set remove_local=1 where name=?", (key,))
    elif op == "resolve":
        if not row[3]:
            raise ValueError("No conflict")
        other = json.loads(row[3])
        if args[2] == "show":
            print(json.dumps({"local": read(path), "remote": other["body"]}, ensure_ascii=False))
            return
        if args[2] == "remote":
            backup(home, key, read(path))
            write(path, other["body"])
        elif args[2] != "local":
            raise ValueError("Expected show, local or remote")
        with db:
            db.execute(
                "update library set rev=?,body=?,conflict=null,remove_local=? where name=?",
                (other["rev"], other["body"], row[4] if args[2] == "local" else 0, key),
            )


def backup(home, key, body):
    if body is not None:
        write(home / "backups" / (key.replace("/", "-") + "-" + uuid.uuid4().hex + ".md"), body)


def parse(blob, box, rid):
    doc = json.loads(box.decrypt(blob))
    if doc["schema"] != "wk-library-1" or doc["vault"] != rid or type(doc["generation"]) is not int:
        raise ValueError("Incompatible capability vault")
    for key, item in doc["entries"].items():
        checked(key)
        if not re.fullmatch("[a-f0-9]{32}", item["rev"]):
            raise ValueError("Bad revision")
        valid(item["body"])
    return doc


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def follow_sources(db, home):
    # One-way, explicit source opt-in. Never replace a user's original Skill.
    for key, src, prior in db.execute("select * from sources").fetchall():
        source = Path(src)
        if not source.is_file() or source.is_symlink():
            continue
        new = read(source)
        if new is None or fingerprint(new) == prior:
            continue
        path = location(home, key)
        current = read(path)
        if current != new and current is not None and fingerprint(current) != prior:
            raise RuntimeError("Source and shared copy both changed: " + key + "; detach and merge")
        if current != new:
            write(path, new)
        with db:
            db.execute("update sources set last_hash=? where name=?", (fingerprint(new), key))


def reconcile(db, home, remote, box):
    setup(db)
    follow_sources(db, home)
    for attempt in range(4):
        try:
            sha, cipher = remote.read()
            doc = parse(cipher, box, remote.id)
        except FileNotFoundError:
            sha = None
            doc = dict(schema="wk-library-1", vault=remote.id, generation=0, entries={})
        entries = doc["entries"]
        generation = db.execute("select generation from library_meta where id=1").fetchone()
        if generation and doc["generation"] < generation[0]:
            raise ValueError("Remote library rollback")
        previous = {r[0]: r[1:] for r in db.execute("select * from library")}
        planned = []
        changed = False
        # Device presence is opt-in and shares only an alias, OS and coarse time.
        prefs = dict(db.execute("select key,value from sync_config"))
        peers = doc.setdefault("devices", {})
        identity = prefs.get("device_id")
        if not isinstance(peers, dict):
            raise ValueError("Invalid devices")
        if identity:
            if prefs.get("device_share") == "1":
                device = {
                    "alias": prefs.get("device_alias", platform.system()),
                    "os": platform.system(),
                    "time": int(time.time() // 21600) * 21600,
                }
                if peers.get(identity) != device:
                    peers[identity] = device
                    changed = True
            elif peers.pop(identity, None) is not None:
                changed = True
        for key in sorted(set(entries) | set(previous)):
            rev, base, conflict, remove = previous.get(key, (None, None, None, 0))
            if rev and key not in entries:
                raise ValueError("Remote entry missing")
            path = location(home, key)
            current = read(path)
            local = None if remove else current
            other = entries.get(key, dict(rev=None, body=None))
            edited = bool(remove or local != base or (not rev and key in previous))
            if key not in previous and current is None:
                edited = False
            if edited and other["rev"] != rev and local != other["body"]:
                planned.append((key, current, None, json.dumps(other)))
                continue
            if edited and local != other["body"]:
                if local is None and not remove:
                    # A missing file is not authorization to delete remote content.
                    local = other["body"]
                else:
                    other = entries[key] = dict(rev=uuid.uuid4().hex, body=local)
                    changed = True
            if not other["rev"] and remove:
                other = entries[key] = dict(rev=uuid.uuid4().hex, body=None)
                changed = True
            planned.append((key, current, other, None))
        if changed:
            doc["generation"] += 1
            blob = box.encrypt(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode())
            if len(blob) > 950000:
                raise OverflowError("Shared library too large")
            try:
                remote.put(sha, blob)
            except FileExistsError:
                continue
        with db:
            for key, current, other, conflict in planned:
                path = location(home, key)
                if read(path) != current:
                    continue
                if conflict:
                    db.execute("insert or ignore into library(name) values(?)", (key,))
                    db.execute("update library set conflict=? where name=?", (conflict, key))
                    continue
                if current != other["body"]:
                    backup(home, key, current)
                    write(path, other["body"])
                db.execute(
                    "insert or replace into library values(?,?,?,null,0)",
                    (key, other["rev"], other["body"]),
                )
            others = [v for k, v in peers.items() if k != identity and isinstance(v, dict)]
            db.execute(
                "insert or replace into sync_config values('peer_list',?)", (json.dumps(others),)
            )
            db.execute("insert or replace into library_meta values(1,?)", (doc["generation"],))
        return
    raise RuntimeError("Concurrent edits, retry next cycle")
