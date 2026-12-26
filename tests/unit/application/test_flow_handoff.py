import pytest

from workkit_app.application import flow_handoff, flows, sessions


def test_preview_matches_injected_context(db, workspace):
    flows.setup(db)
    key = flows.start(
        db,
        dict(
            name="周报",
            rules="先核对",
            steps=["核对", dict(id="finish", text="整理", needs=["step-1"])],
        ),
    )["id"]
    flows.advance(db, key, 0, "done", "已核对")
    flows.advance(db, key, 1, "fail", "缺少说明")
    sessions.save(db, "global", "policy", "pref", "整理偏好不应出现")
    db.commit()
    before = db.total_changes
    result = flow_handoff.preview(db, key, 2, 3000)
    assert db.total_changes == before
    event = dict(
        hook_event_name="UserPromptSubmit",
        session_id="test",
        turn_id="one",
        cwd=str(workspace),
        prompt=result["command"],
    )
    body = sessions.handle(db, event)["hookSpecificOutput"]["additionalContext"]
    assert body == result["context"] and result["used"] == len(body.encode())
    assert all(x in body for x in ("已核对", "缺少说明", "失败原因", "整理"))
    assert "偏好" not in body and not sessions.handle(db, event)
    assert not sessions.handle(db, dict(event, turn_id="two", prompt=result["command"] + " extra"))
    assert flows.show(db, key)["revision"] == 2
    flows.advance(db, key, 2, "resume", "已补齐")
    assert (
        sessions.handle(db, dict(event, turn_id="three"))["hookSpecificOutput"]["additionalContext"]
        == flow_handoff.STALE
    )


@pytest.mark.parametrize("reason", ["private password", "保密数据", "工作" * 1000])
def test_blocked_handoff_is_all_or_nothing(db, reason):
    flows.setup(db)
    key = flows.start(db, dict(name="不应出现", steps=["核对"]))["id"]
    flows.advance(db, key, 0, "wait", reason)
    result = flow_handoff.preview(db, key, 1, 1000)
    assert "command" not in result and "不应出现" not in str(result) and reason not in str(result)


def test_uninitialized_or_ended_run(db):
    assert flow_handoff.preview(db, "a" * 32, 0, 3000) == dict(context=flow_handoff.STALE)
    flows.setup(db)
    key = flows.start(db, dict(name="demo", steps=["one"]))["id"]
    assert flow_handoff.preview(db, key, 0, 3000)["command"].endswith(" v0")
    flows.advance(db, key, 0, "done", "ok")
    assert flow_handoff.preview(db, key, 1, 3000) == dict(context=flow_handoff.STALE)
