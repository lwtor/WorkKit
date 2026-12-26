import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from workkit_app.application import sessions as wk

with tempfile.TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = wk.open_db()
    a, b = wk.HOME / "a", wk.HOME / "b"
    a.mkdir()
    b.mkdir()

    def ask(path, p):
        wk.handle(
            db, dict(cwd=str(path), prompt=p, session_id="x", hook_event_name="UserPromptSubmit")
        )

    ask(a, "新建任务：本机\n下一步：运行测试")
    ask(b, "新建任务：不可见\n进度：不可见")
    ask(a, "全局记住：月报不可见")
    ask(a, "以后月报列出结论")
    key = db.execute("select task from tasks where scope=?", (wk.directory_id(a),)).fetchone()[0][
        :12
    ]
    before = db.execute("pragma data_version").fetchone()
    cmd = [sys.executable, "-I", "-B", "kit.py"]

    def run(args, data=b""):
        return subprocess.check_output(
            cmd + args, input=data, env=dict(os.environ, WORKKIT_HOME=tmp)
        )

    queries = [
        dict(op="tasks"),
        dict(op="checkpoint", query=key),
        dict(op="preferences", query="月报"),
        dict(op="tasks", scope=str(b)),
        dict(op="forget"),
    ]
    raw = b"x" * 5000 + b"\n" + b"\n".join(json.dumps(x).encode() for x in queries) + b"\n"
    rows = [json.loads(x) for x in run(["serve", str(a)], raw).splitlines()]
    assert "不可见" not in str(rows)
    assert "error" in rows[0] and "error" in rows[-1] and "error" in rows[-2]
    assert rows[1] == json.loads(run(["query", str(a), "tasks"]))
    assert rows[2]["items"][0]["text"] == "运行测试"
    assert "结论" in rows[3]["items"][0]["text"]
    assert before == db.execute("pragma data_version").fetchone()
    db.close()
    db = wk.open_db()
    with db:
        db.execute(
            "insert into project_links values(?,?)", (wk.directory_id(b), wk.directory_id(a))
        )
    with subprocess.Popen(
        cmd + ["serve", str(b)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env=dict(os.environ, WORKKIT_HOME=tmp),
    ) as server:

        def tasks():
            server.stdin.write(b'{"op":"tasks"}\n')
            server.stdin.flush()
            return json.loads(server.stdout.readline())

        assert "本机" in str(tasks())
        with db:
            db.execute("delete from project_links")
        assert tasks().get("error") == "invalid_request"
        server.stdin.close()
        server.wait(timeout=5)
    db.close()
print("PASS CLI + live unlink")

with tempfile.TemporaryDirectory() as tmp:
    wk.HOME = Path(tmp)
    db = wk.open_db()
    from workkit_app.interfaces import cli as kit

    scope = wk.directory_id(tmp)
    task = "abc123abc1234567"
    with db:
        db.execute("insert into tasks values(?,?)", (scope, task))
        wk.save(db, scope, task, "进度", "旧进度")
        wk.save(db, scope, task, "进度", "<b>新进度</b>")
        wk.save(db, scope, task, "下一步", "核对范围")

    def preview():
        return kit.handoff(db, scope, task[:12], wk)

    record = preview()
    assert "旧进度" not in str(record) and "&lt;b&gt;" in record["preview"]
    out = Path(tmp) / "safe.md"

    def save(token):
        return kit.handoff(db, scope, task[:12], wk, out, token)

    assert save(record["token"])["exported"]
    assert out.read_text(encoding="utf8") == record["preview"]
    with db:
        wk.save(db, scope, task, "决策", "调整计划")
    try:
        save(record["token"])
    except ValueError:
        pass
    else:
        raise AssertionError("accepted stale preview")
    with db:
        wk.save(db, scope, task, "待办", "检查密码")
    try:
        preview()
    except ValueError:
        pass
    else:
        raise AssertionError("sensitive handoff")
    assert db.execute("select count(*) from sync_events").fetchone()[0] == 0
    db.close()
print("PASS handoff preview and consent")
