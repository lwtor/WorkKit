from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from workkit_app.application import sessions as wk
from workkit_app.interfaces import cli as kit

with TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = wk.open_db()
    a, b, c = [wk.HOME / name / "repo" for name in ("main", "worktree", "other")]
    for path in (a, b, c):
        path.mkdir(parents=True)

    def ask(path, prompt):
        return (
            wk.handle(
                db,
                dict(
                    cwd=str(path), prompt=prompt, session_id="s", hook_event_name="UserPromptSubmit"
                ),
            )
            .get("hookSpecificOutput", {})
            .get("additionalContext", "")
        )

    def call(action, path=b, token=""):
        return kit.project_action(
            db, SimpleNamespace(alias="work", operation=action, directory=path, token=token), wk
        )

    ask(a, "新建任务：主线\n进度：已就绪")
    ask(b, "新建任务：分支\n进度：本地记录")
    call("create", a)
    plan = call("preview")
    assert plan["original"]["records"] == plan["effective"]["records"] == 1
    assert "已就绪" not in ask(b, "恢复任务：主线")
    try:
        call("link", c, plan["token"])
    except ValueError:
        pass
    else:
        raise AssertionError("wrong folder")
    call("link", b, plan["token"])
    assert "已就绪" in ask(b, "恢复任务：主线")
    assert "已就绪" not in ask(c, "恢复任务：主线")
    assert call("list")[0]["linked"] == 1
    call("unlink")
    assert "本地记录" in ask(b, "恢复任务：分支")
    assert db.execute("select count(*) from sync_events").fetchone()[0] == 0
    db.close()
print("PASS project mapping")
