from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import kit
import workkit as wk


def rejected(fn,*args):
    try:
        fn(*args)
    except (ValueError,FileExistsError):
        return
    raise AssertionError("Should reject")


with TemporaryDirectory() as temp:
    wk.HOME=Path(temp)/"original"
    db=wk.open_db()
    with db:
        wk.save(db,"project","task","约束","只读样例")
    with kit.ledger() as ledger:
        ledger.execute("insert into deployed values('one','two','three',1,null)")
    ledger.close()
    (wk.HOME/"not-included").write_text("excluded")
    folder=Path(temp)/"snapshot"
    doc=kit.backup(wk.HOME,folder)
    assert kit.verify_backup(folder)==doc and len(doc["files"])==2
    rejected(kit.backup,wk.HOME,folder)
    rejected(kit.backup,wk.HOME,wk.HOME/"wrong")
    with db:
        wk.save(db,"project","task","约束","较新")
    copy=sqlite3.connect(folder/"state.sqlite")
    assert copy.execute("select body from events").fetchall()==[("只读样例",)]
    copy.close()
    assert kit.verify_backup(folder)==doc
    (folder/"deployments.sqlite").write_bytes(b"changed")
    rejected(kit.verify_backup,folder)
    assert db.execute("select count(*) from events").fetchone()[0]==2
    db.close()
print("PASS SQLite snapshot + verification")
