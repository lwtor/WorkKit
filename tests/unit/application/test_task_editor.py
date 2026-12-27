import json

import pytest

from workkit_app.application import history, sessions, task_editor
from workkit_app.diagnostics import ValidationError


def test_create_and_resume(db, workspace):
    path = workspace / "sessions/2026/12/27/demo.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(type="session_meta", payload=dict(cwd=str(workspace)))))
    meta = history.discover(workspace)[0][0]
    request = dict(
        group=meta["group"],
        scope=sessions.project_scope(db, workspace),
        nonce="a" * 32,
        title="整理周报",
        step="核对实际数据",
    )
    for invalid in (
        dict(scope="other"),
        dict(title=" "),
        dict(step="换行\n内容"),
        dict(nonce=""),
        dict(group="unknown"),
    ):
        with pytest.raises(ValidationError):
            task_editor.create(db, workspace, request | invalid)
    assert not db.execute("select * from tasks").fetchall()
    row = task_editor.create(db, workspace, request)
    assert row == task_editor.create(db, workspace, request)
    assert db.execute("select count(*) from tasks").fetchone() == (1,)
    with pytest.raises(ValidationError):
        task_editor.create(db, workspace, request | dict(step="另一项"))
    event = dict(
        cwd=str(workspace),
        session_id="new",
        hook_event_name="UserPromptSubmit",
        prompt="恢复任务 " + row["task"][:12],
    )
    assert "核对实际数据" in sessions.handle(db, event)["hookSpecificOutput"]["additionalContext"]
    assert "核对实际数据" not in str(
        sessions.handle(db, event | dict(cwd=str(workspace / "other")))
    )
