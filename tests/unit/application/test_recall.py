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


def test_history_and_conflicts(db):
    from workkit_app.application.records import change_memory, memory_rev, preference_details

    for scope, body in [("here", "标题左对齐"), ("global", "标题右对齐"), ("other", "标题右对齐")]:
        sessions.save(db, scope, "policy", "pref", body)
    db.commit()

    def request():
        return dict(op="memory", id=1, rev=memory_rev(db, 1))

    assert preference_details(db, request()) == dict(history=[], conflicts=[2])
    memory_repository.mute(db, 2)
    db.commit()
    assert not preference_details(db, request())["conflicts"]
    with db:
        change_memory(db, dict(request(), body="标题居中"))
    assert not preference_details(db, request())["history"]
    for i in range(7):
        with db:
            change_memory(db, dict(request(), body=f"标题格式{i}", snapshot=True))
    versions = preference_details(db, request())["history"]
    assert [v["body"] for v in versions] == [f"标题格式{i}" for i in range(5, 0, -1)]
    with db:
        change_memory(db, dict(request(), body=versions[0]["body"], clearHistory=True))
    assert not preference_details(db, request())["history"]
    assert sessions.preferences(db, "here", "格式")[0].endswith("标题格式5")
    with db:
        change_memory(db, dict(request(), body="标题居中", snapshot=True))
    with db:
        change_memory(db, dict(request(), op="forget"))
    assert not memory_repository.history(db, 1).fetchall()


def test_independent_unrelated_queries(db):
    sessions.save(db, "global", "policy", "pref", "标题左对齐")
    sessions.save(db, "here", "policy", "pref", "周报先列风险")
    sessions.save(db, "other", "policy", "pref", "预算按部门汇总")
    for query in (
        "下周天气",
        "生成会议纪要",
        "采购预算",
        "Java 代码",
        "季度工作总结",
        "准备演示文稿",
        "客户名单",
        "核对合同",
    ):
        assert sessions.preferences(db, "here", query) == [], query


def test_project_override_and_global_fallback(db):
    sessions.save(db, "global", "policy", "pref", "标题左对齐")
    assert sessions.preferences(db, "here", "我有哪些偏好") == ["偏好#1 标题左对齐"]
    sessions.save(db, "here", "policy", "pref", "标题右对齐")
    assert sessions.preferences(db, "here", "标题") == ["偏好#2 标题右对齐"]
    assert sessions.preferences(db, "here", "我有哪些偏好") == ["偏好#2 标题右对齐"]
    memory_repository.mute(db, 2)
    assert sessions.preferences(db, "here", "标题") == ["偏好#1 标题左对齐"]


def test_duplicates_and_short_words(db):
    sessions.save(db, "global", "a", "pref", "周报列出风险")
    for i in range(12):
        sessions.save(db, "global", str(i), "pref", "周报先写成果")
    rows = sessions.explain_preferences(db, "here", "周报", "balanced")["candidates"]
    assert [r["id"] for r in rows if r["included"]] == [13, 1]
    sessions.save(db, "global", "a", "pref", "Go 使用标准格式")
    sessions.save(db, "global", "b", "pref", "Google 文档")
    assert sessions.preferences(db, "here", "go") == ["偏好#14 Go 使用标准格式"]


def test_hook_project_wins(db, workspace):
    scope = sessions.project_scope(db, workspace)
    sessions.save(db, scope, "policy", "pref", "标题右对齐")
    sessions.save(db, "global", "policy", "pref", "标题左对齐")
    db.commit()
    result = sessions.handle(
        db,
        dict(
            cwd=str(workspace),
            session_id="s",
            turn_id="1",
            hook_event_name="UserPromptSubmit",
            prompt="整理标题",
        ),
    )
    body = result["hookSpecificOutput"]["additionalContext"]
    assert "标题左对齐" not in body and "标题右对齐" in body


def test_short_numbers_do_not_recall(db):
    sessions.save(db, "global", "a", "pref", "月报风险12")
    assert not sessions.preferences(db, "here", "你好 12")
