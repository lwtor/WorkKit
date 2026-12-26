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
