from pathlib import Path
from tempfile import TemporaryDirectory
import workkit as wk
import kit

with TemporaryDirectory() as tmp:
    wk.HOME=Path(tmp)
    db=wk.open_db()
    with db:
        for scope in ["first","second"]:
            wk.save(db,scope,"policy","pref","月报 格式")
            wk.save(db,scope,"policy","pref","月报  格式")
            wk.save(db,scope,"policy","待办","月报 格式")
    groups=kit.duplicate_groups(db)
    assert len(groups)==2
    group=groups[0]
    token=group["token"]
    def count():
        return len(wk.preferences(db,group["scope"],"月报"))
    assert count()==2
    kit.review(db,"fold",token)
    assert count()==1 and len(kit.review(db,"folded",None))==1
    assert len(kit.duplicate_groups(db))==1
    kit.review(db,"undo",token)
    assert count()==2
    kit.review(db,"fold",token)
    with db:
        db.execute("delete from events where id=?",(group["keep"],))
    assert not kit.review(db,"folded",None)
    try:
        kit.review(db,"fold",token)
    except ValueError:
        pass
    else:
        raise AssertionError("stale fold")
    db.close()
print("PASS reversible preference review")
