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
