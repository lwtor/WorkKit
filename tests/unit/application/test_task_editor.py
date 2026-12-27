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


def test_edit_and_archive(db, workspace):
    from workkit_app.application.records import task_detail

    sessions.handle(
        db,
        dict(
            cwd=str(workspace),
            session_id="one",
            hook_event_name="UserPromptSubmit",
            prompt="新建任务：整理周报",
        ),
    )
    scope, task = db.execute("select scope,task from tasks").fetchone()

    def request(action):
        d = dict(scope=scope, task=task)
        return dict(**d, action=action, revision=task_detail(db, d)["revision"])

    stale = request("archive")
    task_editor.change(db, dict(**request("note"), kind="进度", note="正文完成"))
    with pytest.raises(ValidationError):
        task_editor.change(db, stale)
    task_editor.change(db, request("archive"))
    assert not db.execute("select * from bindings").fetchall()
    with pytest.raises(ValidationError):
        task_editor.change(db, dict(**request("note"), kind="下一步", note="不允许写入"))
    task_editor.change(db, request("reopen"))
    result = task_detail(db, request("note"))
    assert not result["archived"] and result["notes"][0]["body"] == "正文完成"


def test_scope_filter_precedes_pagination(db):
    from workkit_app.application.records import task_page
    from workkit_app.infrastructure.persistence import task_repository as tasks

    for n in range(21):
        project = "other" if n else "chosen"
        tasks.ensure(db, project, str(n))
        tasks.touch(db, project, str(n), n)
    assert task_page(db, {})["more"]
    result = task_page(db, {"scope": "chosen"})
    assert len(result["rows"]) == 1 and result["rows"][0]["scope"] == "chosen"
    assert not result["more"]
    with pytest.raises(ValidationError):
        task_page(db, {"scope": 123})


def test_summary_limits_history_and_masks_sensitive_notes(db):
    from workkit_app.application.records import task_summary

    for kind, body in [
        ("下一步", "旧事项"),
        ("下一步", "核对新内容"),
        ("进度", "含密码的历史内容"),
        ("待办", "长" * 600),
    ]:
        sessions.save(db, "a", "task", kind, body)
    sessions.save(db, "b", "task", "约束", "另一项目")
    text = task_summary(db, "a", "task", "演示任务")
    assert "核对新内容" in text and "旧事项" not in text
    assert "密码" not in text and "已隐藏" in text
    assert "另一项目" not in text and text.count("长") == 500
