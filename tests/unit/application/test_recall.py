from tests.recall_benchmark import measure
from workkit_app.application import sessions
from workkit_app.infrastructure.persistence import memory_repository


def test_relevance():
    assert all(measure())


def test_private_muted_and_other_projects(db):
    for scope, body in [
        ("global", "周报简洁"),
        ("other", "周报外部"),
        ("here", "周报暂停"),
        ("here", "周报密码"),
    ]:
        sessions.save(db, scope, "policy", "pref", body)
    memory_repository.mute(
        db, db.execute("select id from events where body='周报暂停'").fetchone()[0]
    )
    assert sessions.preferences(db, "here", "周报") == ["偏好#1 周报简洁"]
    assert not sessions.preferences(db, "here", "记得")


def test_preview_explains_duplicates_without_writes(db):
    sessions.save(db, "global", "policy", "pref", "月报  先写成果")
    sessions.save(db, "here", "policy", "pref", "月报 先写成果")
    db.execute("insert into pref_sources values(2,1)")
    before = db.total_changes
    result = sessions.explain_preferences(db, "here", "月报", "light")
    first, second = result["candidates"]
    assert first["included"] and first["sources"] == [1]
    assert not second["included"] and second["duplicate_of"] == first["id"]
    assert db.total_changes == before and "成果" not in str(result)


def test_task_categories(db):
    from workkit_app.application.records import search_memories

    categories = ("进度", "下一步", "约束", "决策", "待办")
    for kind in categories:
        sessions.save(db, "here", "one", kind, "更新周报")
        sessions.save(db, "other", "two", kind, "更新周报")
    for kind in categories:
        result = search_memories(db, dict(category=kind, scope="here", query="周报"))
        assert result["total"] == 1 and result["rows"][0]["kind"] == kind


def test_actual_context_only(db, workspace):
    from workkit_app.application.records import search_memories

    sessions.save(db, "global", "policy", "pref", "周报先列风险")
    sessions.save(db, "global", "policy", "pref", "周报" + "长" * 500)
    db.execute("insert or replace into sync_config values('mode','light')")
    db.commit()
    event = dict(
        hook_event_name="UserPromptSubmit",
        session_id="test",
        turn_id="one",
        cwd=str(workspace),
        prompt="整理周报",
    )
    sessions.explain_preferences(db, "global", "周报", "light")
    assert all(r["hits"] == 0 for r in search_memories(db, {})["rows"])
    assert "周报先列风险" in sessions.handle(db, event)["hookSpecificOutput"]["additionalContext"]
    assert sessions.handle(db, event) == {}
    assert [r["hits"] for r in search_memories(db, {})["rows"]] == [0, 1]
    memory_repository.edit(db, "月报", 1)
    assert memory_repository.usage(db, 1).fetchone()[1:] == (0, None)
    memory_repository.remove(db, 1)
    assert not memory_repository.usage(db, 1).fetchone()


def test_inactive_suggestions(db):
    from workkit_app.application.records import search_memories

    sessions.save(db, "global", "policy", "pref", "周报简明")
    query = dict(category="长期未注入")
    assert not search_memories(db, query)["total"]
    db.execute("update preference_usage set since=1")
    assert search_memories(db, query)["total"] == 1
    memory_repository.mute(db, 1)
    assert not search_memories(db, query)["total"]
