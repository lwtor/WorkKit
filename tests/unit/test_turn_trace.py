import json

from workkit_app.application import turn_trace


def test_local_history(db):
    with db:
        for i in range(65):
            turn_trace.record(db, "a", str(i), sid="short")
        turn_trace.record(db, "a", "64", status="done")
        turn_trace.record(db, "a", "64", sid="duplicate")
        rows = turn_trace.recent(db, "a")
        assert len(rows) == 60 and rows[0]["sid"] == "short" and rows[0]["status"] == "done"
        assert not turn_trace.recent(db, "b")
        assert turn_trace.evidence_rows(["abc", "密码", "test"], json.dumps("abc")) == [
            dict(text="abc", sent=True),
            dict(text="已隐去敏感内容", sent=False),
            dict(text="test", sent=False),
        ]
