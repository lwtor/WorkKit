import sqlite3
import flows
from tempfile import TemporaryDirectory
from pathlib import Path

with TemporaryDirectory() as tmp:
    path = Path(tmp) / "state.sqlite"
    db = sqlite3.connect(path)
    flows.setup(db)
    for bad in ({}, {"name": "a", "steps":[]}, {"name":"b","steps":[{"run":"ls"}]}):
        try:
            flows.start(db, bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    spec = dict(name="测试", rules="先检查", steps=["一","二"])
    first = flows.start(db, spec)
    key = first["id"]
    spec["steps"].clear()
    db.close()
    db = sqlite3.connect(path)
    flows.setup(db)
    assert flows.show(db, key) == first
    assert flows.recent(db)[0]["current"] == "一"
    db.close()
print("PASS flows")
