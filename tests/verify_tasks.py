import tempfile
from pathlib import Path

from workkit_app.application import sessions as wk

with tempfile.TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = wk.open_db()

    def ask(prompt, session="a", folder="repo"):
        msg = dict(
            cwd=str(wk.HOME / folder),
            session_id=session,
            hook_event_name="UserPromptSubmit",
            prompt=prompt,
        )
        return wk.handle(db, msg).get("hookSpecificOutput", {}).get("additionalContext", "")

    assert "开发" in ask("新建任务：开发\n约束：仅离线")
    assert "仅离线" in ask("继续任务：开发", "b")
    assert "仅离线" not in ask("恢复任务：开发", "b", "other")
    key = db.execute("select task from tasks").fetchone()[0][:12]
    assert key in ask("任务列表")
    ask("新建任务 开发\n待办：另一个")
    assert key in ask("恢复任务：开发") and "仅离线" not in ask("恢复任务：开发")
    assert "仅离线" in ask("恢复任务 " + key)
    assert "仅离线" in ask("继续")
    assert not ask("新建任务：密码")
    db.close()
    db = wk.open_db()
    assert "已归档" in ask("归档任务 " + key, "admin")
    assert key not in ask("任务列表")
    assert key in ask("归档列表")
    assert "仅离线" not in ask("恢复任务 " + key)
    assert "另一个" in ask("继续任务：开发", "b")
    assert key not in ask("归档列表", folder="other")
    assert "已重开" in ask("重开任务 " + key)
    assert "仅离线" in ask("恢复任务 " + key)
    for n in range(6):
        ask(f"新建任务：项目{n}")
    assert "项目5" in ask("任务列表") and key in ask("任务列表 2")
    db.close()
    db = wk.open_db()
    ask("新建任务：检查点\n决策：保留本地\n下一步：旧提示\n进度：准备中")
    ask("下一步：测试分页\n进度：已开发\n决策：分批发布")
    db.close()
    db = wk.open_db()
    card = ask("恢复任务：检查点", "fresh")
    assert all(x in card for x in ("保留本地", "分批发布", "测试分页", "已开发"))
    assert all(x not in card for x in ("旧提示", "准备中"))
    assert db.execute("select count(*) from sync_events").fetchone()[0] == 0
    assert not ask("下一步：填写密码")
    db.close()
print("PASS tasks")

with tempfile.TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = wk.open_db()
    ask("新建任务：保留\n约束：保留状态")
    key = db.execute("select task from tasks").fetchone()[0][:12]
    for command in (
        "任务列表 0",
        "归档任务 abc",
        "恢复任务 " + key + "bad-suffix",
        "继续任务：",
        "重开任务",
    ):
        assert "格式有误" in ask(command + "\n进度：误写记录")
    assert not db.execute("select 1 from events where body='误写记录'").fetchone()
    assert "保留状态" in ask("继续")
    for i in range(6):
        ask("新建任务：" + str(i) + "🎨" * 39)
    db.execute("insert or replace into sync_config values('mode','light')")
    result = ask("任务列表")
    assert "任务列表 2" in result and len(result.encode()) <= 1000
    assert key in ask("任务列表 2")
    db.close()
print("PASS invalid commands and light list budgets")
from workkit_app.interfaces import cli as kit

with tempfile.TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = wk.open_db()
    ask("新建任务：轮换\n进度：阶段甲\n下一步：核对甲")
    key = db.execute("select task from tasks").fetchone()[0][:12]
    original = db.execute("select id from events where body='核对甲'").fetchone()[0]
    ask("进度：阶段乙\n下一步：核对乙")
    ask("进度：阶段甲\n下一步：核对甲")
    db.close()
    db = wk.open_db()
    card = ask("继续任务：轮换", "fresh")
    assert "阶段甲" in card and "核对甲" in card and "阶段乙" not in card and "核对乙" not in card
    scope = wk.directory_id(wk.HOME / "repo")
    rows = kit.read_context(db, scope, dict(op="checkpoint", query=key))["items"]
    assert rows[0]["id"] == original and len(rows) == 4
    db.execute("delete from events where id=?", (original,))
    assert not db.execute("select 1 from task_activity where ref=?", (original,)).fetchone()
    assert "核对乙" in ask("继续")
    db.close()
print("PASS latest task note and stable ids")
