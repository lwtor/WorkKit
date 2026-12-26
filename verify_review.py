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

with TemporaryDirectory() as tmp:
    wk.HOME=Path(tmp)
    db=wk.open_db()
    with db:
        for n in range(6):
            wk.save(db,"local","policy","pref","周报成果"+"长"*140+str(n))
        wk.save(db,"other","policy","pref","周报成果不可见")
    before=db.total_changes
    result=wk.explain_preferences(db,"local","生成周报成果","light")
    assert len(result["candidates"])==5 and result["used_bytes"]<=1000
    assert any(not r["included"] for r in result["candidates"])
    assert all("周报" in r["matched"] and r["scope"]=="local" for r in result["candidates"])
    assert "长" not in str(result)
    recent=wk.explain_preferences(db,"local","记忆","balanced")
    assert recent["candidates"][0]["reason"]=="recent"
    assert db.total_changes==before
    db.close()
print("PASS explain")
with TemporaryDirectory() as tmp:
    import workspace_data as wd
    wk.HOME=Path(tmp)
    db=wk.open_db()
    with db:
        for i in range(16):
            wk.save(db,"work","policy","pref",f"项目 {i}")
            wk.save(db,"work","policy","pref",f"项目  {i}")
    assert wd.review_page(db,"candidates",1)["more"]
    results=wd.review_page(db,"candidates",2)
    group=results["groups"][0]
    assert not results["more"]
    wd.review(db,"fold",group["token"],2)
    assert wd.review_page(db,"folded",1)["groups"][0]["hidden"]==1
    wd.review(db,"undo",group["token"])
    assert not wd.review_page(db,"folded",1)["groups"]
    db.close()
print("PASS paged review and undo")
