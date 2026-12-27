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


def test_full_archive_search(db):
    flows.setup(db)
    keys = [
        flows.start(db, dict(name=f"年度 Plan{i}", steps=["private body"]))["id"] for i in range(33)
    ]
    for i in (0, 1):
        flows.advance(db, keys[i], 0, "fail" if not i else "wait", "private note")
    matches = flows.search_runs(db, "PLAN", "active")
    assert len(matches["rows"]) == 15 and matches["more"] and "private" not in str(matches)
    assert flows.search_runs(db, "年度", "active", 3)["rows"][0]["id"] == keys[2]
    assert flows.search_runs(db, keys[0][:16].upper(), "failed")["rows"][0]["failed"]
    assert len(flows.search_runs(db, state="waiting")["rows"]) == 2
    assert not flows.search_runs(db, "%")["rows"]
    with pytest.raises(ValueError):
        flows.search_runs(db, page=True)


def test_history_cursor_excludes_new_events(db):
    from workkit_app.application.records import flow_detail, flow_history

    flows.setup(db)
    key = flows.start(db, dict(name="long", steps=["one"]))["id"]
    for rev in range(41):
        flows.advance(db, key, rev, "wait" if rev % 2 == 0 else "resume", str(rev))
    first = flow_detail(db, key)
    assert first["before"] == 22
    flows.advance(db, key, 41, "resume", "new")
    second = flow_history(db, key, first["before"])
    last = flow_history(db, key, second["before"])
    assert last["before"] is None
    assert [h["revision"] for page in (first, second, last) for h in page["history"]] == list(
        range(41, 0, -1)
    )
    with pytest.raises(ValueError):
        flow_history(db, key, -1)


def test_failures_separate_from_normal_waits(db):
    flows.setup(db)
    spec = dict(name="check", steps=["one"])
    for actions in [("wait", "resume", "fail", "resume", "fail", "cancel"), ("fail",)]:
        key = flows.start(db, spec)["id"]
        for rev, action in enumerate(actions):
            flows.advance(db, key, rev, action, "private failure note")
    group = flows.insights(db)["groups"][0]
    assert (group["waits"], group["failures"], group["retries"]) == (4, 3, 1)
    assert group["failure_steps"] == [dict(step="step-1", failures=3, retries=1)]
    assert "private failure note" not in str(group)


def test_gate_preview_wait_and_approval(db):
    flows.setup(db)
    key = flows.start(
        db, dict(name="验收", steps=["检查", dict(id="check", text="判断", needs=["step-1"])])
    )["id"]
    flows.advance(db, key, 0, "done", "PASS")
    before = db.total_changes
    assert flows.gate(db, key, 1, "step-1", "PASS")["action"] == "done"
    with pytest.raises(ValueError):
        flows.gate(db, key, 1, "other", "PASS", True)
    assert db.total_changes == before
    assert flows.gate(db, key, 1, "step-1", "pass", True)["state"] == "waiting"
    with pytest.raises(RevisionConflict):
        flows.gate(db, key, 1, "step-1", "PASS", True)
    flows.advance(db, key, 2, "resume", "reviewed")
    result = flows.gate(db, key, 3, "step-1", "PASS", True)
    assert result["state"] == "completed" and "PASS" not in str(result)
