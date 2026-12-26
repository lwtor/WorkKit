import json
import tempfile
from pathlib import Path

from tests.verify_sync import Fake
from workkit_app.application import sync as z
from workkit_app.application.sync import Fernet, wk

with tempfile.TemporaryDirectory() as tmp:
    box = Fernet(Fernet.generate_key())
    remote = Fake(box)

    def device(name):
        wk.HOME = Path(tmp) / name
        db = wk.open_db()
        with db:
            z.setcfg(db, "rid", remote.id)
        return db

    a, b = device("a"), device("b")
    assert z.archive_check(a)["events"] == 0

    def push(db):
        db.commit()
        z.sync(db, remote, box)

    wk.enqueue(a, "demo", "共享交接", "original")
    push(a)
    push(b)
    wk.enqueue(a, "demo", "共享交接", "branch A")
    wk.enqueue(b, "demo", "取消共享", "")
    push(a)
    push(b)
    push(a)
    assert len(wk.heads(b, "demo")) == 2
    for db in (a, b):
        items = [
            json.loads(doc) for (doc,) in db.execute("select doc from sync_events order by rowid")
        ]
        idx, parts = z.segment_pack(items, box, remote.id, target=1)
        assert list(z.segment_restore(idx, parts, box, remote.id).values()) == items
        for bad in (parts[:-1], parts[::-1], parts + [parts[0]]):
            try:
                z.segment_restore(idx, bad, box, remote.id)
            except ValueError:
                pass
            else:
                raise AssertionError("incomplete archive")
    wk.enqueue(a, "demo", "取消共享", "")
    push(a)
    push(b)
    assert wk.heads(b, "demo")[0]["kind"] == "取消共享"
    with a:
        for i in range(950):
            wk.enqueue(a, "item" + str(i), "共享偏好", "中" * 300)
    report = z.archive_check(a)
    assert report["segments"] > 1 and report["largest_segment"] <= 950000
    assert a.execute("select count(*) from sync_events where sent=0").fetchone()[0] == 950
    assert len(z.decode(remote.read()[1], box, remote.id)) == 4
    a.close()
    b.close()
print("PASS segmented restore + v1 compatibility")
