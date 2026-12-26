import tempfile
from pathlib import Path
import workkit as wk

with tempfile.TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = wk.open_db()
    def ask(prompt, session="a", folder="repo"):
        msg = dict(cwd=str(wk.HOME/folder), session_id=session,
                   hook_event_name="UserPromptSubmit",prompt=prompt)
        return wk.handle(db,msg).get("hookSpecificOutput",{}).get("additionalContext","")

    assert "开发" in ask("新建任务：开发\n约束：仅离线")
    assert "仅离线" in ask("继续任务：开发","b")
    assert "仅离线" not in ask("恢复任务：开发","b","other")
    key = db.execute("select task from tasks").fetchone()[0][:12]
    assert key in ask("任务列表")
    ask("新建任务 开发\n待办：另一个")
    assert key in ask("恢复任务：开发") and "仅离线" not in ask("恢复任务：开发")
    assert "仅离线" in ask("恢复任务 "+key)
    assert "仅离线" in ask("继续")
    assert not ask("新建任务：密码")
    db.close()
print("PASS tasks")
