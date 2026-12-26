"""Run the installed local tools in a disposable user profile, without site packages."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

SOURCE = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-I", "-S", "-B"]


def exercise(base):
    user = base / "Demo Profile"
    codex = user / ".codex"
    home = user / ".workkit"
    runtime = home / "runtime"
    project = base / "项目 A"
    project.mkdir()
    user.mkdir()
    env = dict(os.environ, HOME=str(user), USERPROFILE=str(user), CODEX_HOME=str(codex))
    env.pop("WORKKIT_HOME", None)
    env.pop("WORKKIT_MODE", None)

    def call(script, *args, data=None):
        cmd = PY + [str(script), *map(str, args)]
        return subprocess.check_output(cmd, cwd=base, env=env, input=data, timeout=30)

    # Do not attempt installation unless the interpreter resolved the disposable profile.
    probe = call(
        "-c", "from pathlib import Path; import os; print(Path.home().samefile(os.environ['HOME']))"
    )
    assert probe.strip() == b"True"

    def installer(action):
        return call(SOURCE / "install.py", action)

    assert not json.loads(installer("plan-local"))["blockers"]
    assert not home.exists()
    installer("local")
    config = json.loads((codex / "hooks.json").read_bytes())
    for name in ("SessionStart", "UserPromptSubmit", "Stop"):
        hook = config["hooks"][name][0]["hooks"][0]
        assert hook["command"].endswith(("workkit.py", 'workkit.py"')) and hook["timeout"] == 5

    def ask(event, sid, **fields):
        record = dict(cwd=str(project), session_id=sid, hook_event_name=event, **fields)
        result = json.loads(
            call(runtime / "workkit.py", data=json.dumps(record, ensure_ascii=False).encode())
        )
        return result.get("hookSpecificOutput", {}).get("additionalContext", "")

    def kit(*args):
        return json.loads(call(runtime / "kit.py", *args))

    assert not ask("SessionStart", "one")
    assert "项目周报" in ask(
        "UserPromptSubmit", "one", prompt="新建任务：项目周报\n下一步：核对测试结果"
    )
    ask("Stop", "one", last_assistant_message="进度：已整理项目变更")
    card = ask("UserPromptSubmit", "two", prompt="继续任务：项目周报")
    assert "核对测试结果" in card and "已整理项目变更" in card
    task = kit("query", project, "tasks")["items"][0]
    assert task["name"] == "项目周报"
    run = kit("flow", "start", SOURCE / "examples" / "release.json")
    kit("flow", "wait", run["id"], 0, "等待测试")
    kit("flow", "resume", run["id"], 1, "测试已提交")

    # The server chooses its own loopback port. Never inspect an existing dashboard.
    server_code = """
import sys
sys.path.insert(0,sys.argv[1])
from workkit_app.interfaces import dashboard as web
assert web.LOCAL_ONLY
server=web.server(0)
print(server.authority,web.TOKEN,flush=True)
server.serve_forever()
"""
    with subprocess.Popen(
        PY + ["-c", server_code, str(runtime)], cwd=base, env=env, stdout=subprocess.PIPE
    ) as server:
        try:
            address, token = server.stdout.readline().decode().strip().split()
            assert address.startswith("127.0.0.1:")
            url = "http://" + address
            opener = build_opener(ProxyHandler({}))
            with opener.open(url, timeout=5) as page:
                assert page.headers["X-WorkKit-Mode"] == "local"

            def api(op, **d):
                req = Request(
                    url + "/api",
                    data=json.dumps(dict(op=op, **d)).encode(),
                    headers={"Origin": url, "X-WorkKit": token, "Content-Type": "application/json"},
                )
                with opener.open(req, timeout=8) as response:
                    return json.load(response)

            state = api("state")
            assert state["localOnly"] and state["recentTasks"][0]["id"] == task["id"]
            assert state["runs"]["open"][0]["revision"] == 2
            changed = api(
                "flow-action", key=run["id"], revision=2, action="done", body="需求已确认"
            )
            assert changed["revision"] == 3
            try:
                api("sync")
            except HTTPError as exc:
                assert exc.code == 400
            else:
                raise AssertionError("unexpected remote access")
        finally:
            server.terminate()
            server.wait(timeout=10)

    assert kit("flow", "context", run["id"])["inputs"] == {"scope": "需求已确认"}
    snapshot = base / "backup"
    restored = base / "test restore"
    kit("backup", snapshot)
    assert kit("rehearse", snapshot, restored)["counts"]["tasks"] == 1
    env["WORKKIT_HOME"] = str(restored)
    assert kit("query", project, "tasks")["items"][0] == task
    assert kit("flow", "show", run["id"])["revision"] == 3
    del env["WORKKIT_HOME"]
    installer("disable-local")
    assert all(
        not groups for groups in json.loads((codex / "hooks.json").read_bytes())["hooks"].values()
    )
    assert (home / "state.sqlite").exists()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        exercise(Path(tmp))
    print("PASS installed local journey: hooks, HTTP, CLI, recovery, disable")
