import pytest

from workkit_app.application import flows
from workkit_app.diagnostics import RevisionConflict


def test_retry_preserves_previous_step(db, workspace):
    flows.setup(db)
    key = flows.start(
        db, dict(name="demo", steps=["one", dict(id="second", text="two", needs=["step-1"])])
    )["id"]
    first = flows.show(db, key)
    done = flows.advance(db, key, first["revision"], "done", "input")
    failed = flows.advance(db, key, done["revision"], "fail", "missing")
    assert failed["state"] == "waiting" and failed["completed"] == 1
    with pytest.raises(RevisionConflict):
        flows.advance(db, key, done["revision"], "resume", "stale")
    with pytest.raises(ValueError):
        flows.advance(db, key, failed["revision"], "done", "too early")
    retry = flows.advance(db, key, failed["revision"], "resume", "fixed")
    assert flows.context(db, key)["inputs"] == {"step-1": "input"}
    assert flows.advance(db, key, retry["revision"], "done", "result")["state"] == "completed"
    report = workspace / "result.md"
    flows.export_run(db, key, str(report))
    assert "步骤失败" in report.read_text(encoding="utf8")
