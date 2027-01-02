import uuid

from workkit_app.application import knowledge, sessions
from workkit_app.infrastructure.persistence import task_repository as tasks


def note(db, scope, body, task="1234567890abcdef"):
    tasks.ensure(db, scope, task)
    sessions.save(db, scope, task, "决策", body)


def test_project_brief(db, workspace):
    root = workspace / "repo"
    docs = root / "docs"
    docs.mkdir(parents=True)
    (root / ".git").mkdir()
    (root / "pyproject.toml").write_text("secret = invisible")
    (root / "README.md").write_text("never send the body")

    def ask(p):
        resp = sessions.handle(
            db,
            dict(
                cwd=str(docs),
                session_id="intro",
                turn_id=uuid.uuid4().hex,
                hook_event_name="UserPromptSubmit",
                prompt=p,
            ),
        )
        return resp.get("hookSpecificOutput", {}).get("additionalContext", "")

    result = ask("介绍一下这个项目")
    assert (
        "Python" in result
        and "README.md" in result
        and "secret" not in result
        and "never" not in result
    )
    (root / "pyproject.toml").unlink()
    assert "Python" not in ask("项目概览")
    assert not ask("只根据本次输入介绍一下这个项目")
    assert not ask("翻译项目概览")
    assert not ask("你好")


def test_knowledge_respects_bindings_and_archive(db, workspace):
    cwd = str(workspace)
    scope = sessions.project_scope(db, cwd)
    note(db, scope, "SQLite 使用 WAL 模式")
    note(db, scope, "SQLite 密码不可见")
    note(db, "another", "SQLite 外部项目")
    note(db, scope, "SQLite 使用 WAL 模式", "other")
    note(db, scope, "SQLite 已撤销", "old")
    tasks.set_archived(db, scope, "old", True, 1)
    for p in ("项目知识库", "查询项目决策：SQLite", "优化 SQLite 的写入性能"):
        lines = knowledge.lookup(db, scope, cwd, p)
        assert len(lines) == 1 and "WAL" in lines[0] and "记录 #" in lines[0]
    assert not knowledge.lookup(db, scope, cwd, "优化首页颜色")
    assert not knowledge.lookup(db, scope, cwd, "项目约束")


def test_facts_in_conversation(db, workspace):
    import re

    from workkit_app.application.records import search_memories

    def ask(prompt, cwd=workspace):
        return (
            sessions.handle(
                db,
                dict(
                    cwd=str(cwd),
                    session_id=uuid.uuid4().hex,
                    turn_id="1",
                    hook_event_name="UserPromptSubmit",
                    prompt=prompt,
                ),
            )
            .get("hookSpecificOutput", {})
            .get("additionalContext", "")
        )

    prompt = "记下项目知识：本地数据库使用 SQLite"
    ref = re.search(r"#\d+-[a-f0-9]{8}", ask(prompt))[0]
    assert ref in ask(prompt)
    assert ref in ask("查询项目知识库：SQLite")
    assert ref in ask("优化 SQLite 查询")
    assert not ask("查询项目知识库：SQLite", workspace / "other")
    assert not ask("记下项目知识：密码为示例")
    assert "未更改" in ask(f"更正项目知识 {ref}：改为其他数据库", workspace / "other")
    assert "已保存" in ask(f"更正项目知识 {ref}：数据库已迁移到 PostgreSQL")
    assert "未更改" in ask(f"更正项目知识 {ref}：再次更正数据库")
    assert not ask("查询项目知识库：SQLite")
    assert "PostgreSQL" in ask("项目知识库")
    assert search_memories(db, dict(category="项目知识"))["total"] == 1
    assert not search_memories(db, dict(category="任务"))["total"]


def test_recall_normalizes_outer_whitespace_only(db, workspace):
    with db:
        db.execute("insert into repo_heads values('a','r','v2',1,'demo','[]')")
        for path in ["docs/release.md", "docs/github.md", "app/SelfUpdate.kt", "app/Main.kt"]:
            db.execute("insert into repo_files values('a','r',?,'b','源码','入口')", (path,))

    def lookup(prompt):
        return knowledge.lookup(db, "a", str(workspace), prompt)

    hits = lookup("  发布 GitHub Release\r\n")
    assert len(hits) == 1 and "release.md" in hits[0]
    assert not lookup("发布 GitHub\nRelease")
    assert not lookup("发布 Release 密钥")
    assert not lookup("排查 app 其他问题")
    update = lookup("如何更新 app 版本")
    assert len(update) == 1 and "SelfUpdate" in update[0]
    assert knowledge.BRIEF.search("阅读并了解当前这个项目")
