import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from workkit_app.application import sessions as wk
from workkit_app.interfaces import cli as kit


def rejected(fn, *args):
    try:
        fn(*args)
    except (ValueError, FileExistsError):
        return
    raise AssertionError("Should reject")


with TemporaryDirectory() as temp:
    wk.HOME = Path(temp) / "original"
    db = wk.open_db()
    with db:
        wk.save(db, "project", "task", "约束", "只读样例")
        db.execute("insert into tasks values(?,?)", ("project", "task"))
    with kit.ledger() as ledger:
        ledger.execute("insert into deployed values('one','two','three',1,null)")
    ledger.close()
    (wk.HOME / "not-included").write_text("excluded")
    folder = Path(temp) / "snapshot"
    doc = kit.backup(wk.HOME, folder)
    assert kit.verify_backup(folder) == doc and len(doc["files"]) == 2
    rejected(kit.backup, wk.HOME, folder)
    rejected(kit.backup, wk.HOME, wk.HOME / "wrong")
    with db:
        wk.save(db, "project", "task", "约束", "较新")
    copy = sqlite3.connect(folder / "state.sqlite")
    assert copy.execute("select body from events").fetchall() == [("只读样例",)]
    copy.close()
    assert kit.verify_backup(folder) == doc
    restored = Path(temp) / "test-restore"
    report = kit.rehearse(folder, restored, wk.HOME)
    assert report["counts"] == dict(events=1, tasks=1, task_notes=1, managed=1)
    rejected(kit.rehearse, folder, restored, wk.HOME)
    rejected(kit.rehearse, folder, wk.HOME / "new", wk.HOME)
    copy = sqlite3.connect(restored / "state.sqlite")
    assert copy.execute("select body from events").fetchone() == ("只读样例",)
    copy.close()
    (folder / "deployments.sqlite").write_bytes(b"changed")
    rejected(kit.verify_backup, folder)
    rejected(kit.rehearse, folder, Path(temp) / "bad", wk.HOME)
    assert not (Path(temp) / "bad").exists()
    assert db.execute("select count(*) from events").fetchone()[0] == 2
    db.close()
print("PASS SQLite snapshot + verification")
with TemporaryDirectory() as temp:
    wk.HOME = Path(temp) / "original"
    db = wk.open_db()
    db.close()
    folder = Path(temp) / "copy"
    kit.backup(wk.HOME, folder)
    (folder / "state.sqlite").write_bytes(b"invalid database")
    import hashlib
    import json

    manifest = folder / "manifest.json"
    data = json.loads(manifest.read_bytes())
    data["files"]["state.sqlite"] = dict(
        bytes=16, sha256=hashlib.sha256(b"invalid database").hexdigest()
    )
    manifest.write_text(json.dumps(data))
    assert kit.verify_backup(folder) == data
    target = Path(temp) / "invalid"
    try:
        kit.rehearse(folder, target, wk.HOME)
    except sqlite3.DatabaseError:
        assert not target.exists()
    else:
        raise AssertionError("invalid database accepted")
print("PASS damaged rehearsal input")
