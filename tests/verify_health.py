import contextlib
import io
import json
import tempfile
from pathlib import Path

from workkit_app.application import sync as z

with tempfile.TemporaryDirectory() as tmp:
    z.wk.HOME = Path(tmp) / "empty"

    def check(code):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            assert z.doctor() == code
        assert "PRIVATE_FIXTURE" not in buf.getvalue()
        return json.loads(buf.getvalue())

    assert "database_missing" in check(1)["issues"]
    assert not z.wk.HOME.exists()
    db = z.wk.open_db()
    assert check(0)["pending"] == 0
    with db:
        z.setcfg(db, "vault", "PRIVATE_FIXTURE")
        z.setcfg(db, "sync_pause", "1")
        z.setcfg(db, "error", "PRIVATE_FIXTURE")
        db.execute(
            "insert into sync_events values(?,?,?,0)",
            ("id", "PRIVATE_FIXTURE", json.dumps({"body": "PRIVATE_FIXTURE"})),
        )
    result = check(1)
    assert result["pending"] == 1 and "paused_with_pending" in result["issues"]
    with db:
        db.execute("update sync_events set doc=?", (json.dumps({"body": "x" * 800000}),))
    assert "archive_over_limit" in check(1)["issues"]
    db.close()
    db = z.wk.open_db()
    first = z.heartbeat(db, 1000)
    assert "archive_over_limit" in first["issues"]
    with db:
        db.execute("delete from sync_events")
    assert z.heartbeat(db, 4599) == first
    assert z.heartbeat(db, 4600)["events"] == 0
    assert z.latest_health(db)["checked"] == 4600
    assert z.heartbeat(db, 500)["checked"] == 500
    with db:
        z.setcfg(db, "error", "")
    assert "last_sync_failed" not in z.heartbeat(db, 501)["issues"]
    with db:
        z.setcfg(db, "error", "InvalidToken")
    assert "last_sync_failed" in z.heartbeat(db, 502)["issues"]
    db.close()
print("PASS offline doctor and hourly snapshot")
