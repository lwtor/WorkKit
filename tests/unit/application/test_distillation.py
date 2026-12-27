import re
import uuid

import pytest

from workkit_app.application import sessions
from workkit_app.domain.distill import distill


@pytest.mark.parametrize(
    "prompt",
    [
        "这个项目使用 Python 吗？",
        "数据库改成 MySQL",
        "暂时考虑使用 SQLite",
        "如果前端使用 Vue，后端使用 Flask。",
        "本项目使用 SQLite。不要记录。",
        "以下是示例：\n项目使用 Python。",
        "项目使用 Python。密码是12345",
        "数据库使用 SQLite。数据库使用 PostgreSQL。",
        "我希望这个项目使用 Kotlin。",
        "项目使用 Python。\n请翻译成英文。",
        "我们决定使用 Python，还是再讨论一下吧",
        "这个项目使用 Kotlin 吧",
        "之前项目使用 Python。",
        "项目使用 Python。项目已取消。",
        "前端使用 SQLite",
        "我们决定采用一个未确认的方案",
        "项目使用 Python。手机号 13800000000",
        "数据库使用 SQLite。只是举例。",
        "把数据库改成 MySQL",
        "开启WAL模式后数据库锁定问题没有解决",
        "\u0060\u0060\u0060\n项目使用 Kotlin\n\u0060\u0060\u0060",
    ],
)
def test_skip(prompt):
    assert not distill(prompt)


def test_extract():
    assert distill(
        "为了简化部署，我们决定采用 SQLite。前端使用 Vue，后端使用 FastAPI。帮我检查接口。"
    ) == {"数据库": "SQLite（简化部署）", "前端": "Vue", "后端": "FastAPI"}
    assert distill("本项目最低支持 Python 3.11。这个项目使用 Kotlin 开发。") == {
        "约束·Python": "最低版本 3.11",
        "开发语言": "Kotlin",
    }
    assert distill("本项目的数据库从 SQLite 迁移到 PostgreSQL 了。") == {"数据库": "PostgreSQL"}
    assert distill("我们启用WAL后数据库锁定问题已经解决了。") == {
        "经验·数据库锁定": "开启 WAL 模式后已解决"
    }


@pytest.fixture
def ask(db, workspace):
    def run(prompt, project="one", assistant=False):
        data = dict(
            cwd=str(workspace / project),
            session_id=uuid.uuid4().hex,
            turn_id="1",
            hook_event_name="Stop" if assistant else "UserPromptSubmit",
            prompt=prompt,
            last_assistant_message=prompt,
        )
        return sessions.handle(db, data).get("hookSpecificOutput", {}).get("additionalContext", "")

    return run


def test_distill_across_sessions(db, ask):
    ask("为了简化部署，我们决定采用 SQLite。")
    ask("本项目使用 SQLite。")
    ask("数据库采用 MySQL", assistant=True)
    actual = ask("查询项目知识库：数据库")
    assert "SQLite（简化部署）" in actual and "从用户对话提炼" in actual
    assert not ask("查询项目知识库：数据库", "two")
    assert db.execute("select kind,body from events").fetchall() == [
        ("项目知识", "数据库：SQLite（简化部署）")
    ]
    ask("我们决定改用 PostgreSQL")
    result = ask("查看项目决策")
    assert "PostgreSQL" in result and "SQLite" not in result
    ref = re.search(r"#\d+-[a-f0-9]{8}", result)[0]
    assert "已保存" in ask(f"更正项目知识 {ref}：数据库：MariaDB")
    ask("这个项目使用 MySQL。")
    assert "MariaDB" in ask("项目知识库")
    assert db.execute("select count(*) from events").fetchone()[0] == 1


def test_control(db, ask):
    ask("关闭自动知识提炼")
    ask("我们决定使用 Kotlin")
    assert not db.execute("select * from events").fetchall()
    ask("这个项目使用 Python。", "two")
    assert "Python" in ask("项目知识库", "two")
    ask("开启自动知识提炼")
    ask("本项目最低支持 Python 3.11。加了索引后慢查询问题解决了。")
    assert "3.11" in ask("查看项目约束")
    assert "索引" in ask("查看项目经验")
    assert "索引" not in ask("查看项目约束")
    assert "3.11" not in ask("查看项目经验")


def test_plain_choice_and_question(ask):
    ask("那就用 SQLite 吧。")
    assert "SQLite" in ask("这个项目用的是什么数据库？")
    ask("数据库迁移到 MySQL")
    assert "SQLite" in ask("我们现在用什么数据库？")
    ask("本项目的数据库已经迁移到 PostgreSQL 了。")
    assert "PostgreSQL" in ask("我们现在用什么数据库？")
    ask("我们决定使用 Redis。不要提炼。")
    assert not ask("查询项目知识库：Redis")


def test_preview_independent(db, ask):
    from workkit_app.application import knowledge
    from workkit_app.diagnostics import ValidationError

    ask("前端使用 Vue。")
    before = knowledge.summary(db)
    assert before["total"] == before["projects"] == 1
    result = knowledge.preview(
        "数据库使用 SQLite。\n数据库已经迁移到 PostgreSQL 了。", "项目知识库"
    )
    assert result == dict(facts=["数据库：PostgreSQL"], recall=["数据库：PostgreSQL"])
    assert knowledge.summary(db) == before
    assert knowledge.preview("这个项目使用什么数据库？", "项目概览") == dict(facts=[], recall=[])
    with pytest.raises(ValidationError):
        knowledge.preview("x" * 801, "项目概览")
