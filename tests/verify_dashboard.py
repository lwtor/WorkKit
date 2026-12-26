"""Offline P3 tests. No real user databases, credentials, network services or models."""

import json
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from tests.verify_p11 import Fake
from workkit_app.interfaces import dashboard as web
from workkit_app.interfaces.dashboard import Meter, cap, wk, z


def test(root):
    web.CODEX = root / "codex"
    web.roots = lambda: {"Codex": web.CODEX / "skills"}
    web.METER = Meter(web.CODEX)
    web.METER.started = True
    fixture = web.CODEX / "skills" / "example" / "SKILL.md"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("---\nname: example\ndescription: hello\n---\nprivate", encoding="utf8")
    wk.HOME = root / "a"
    db = wk.open_db()
    cap.setup(db)
    z.setcfg(db, "vault", "fixture")
    db.commit()

    def act(op, **args):
        return web.action(db, dict(op=op, **args))

    act("memory", body="月报采用无序列表")
    m = act("state")["memories"][0]
    act("memory", id=m["id"], rev=m["rev"], body="周报使用表格")
    assert not wk.preferences(db, "xx", "生成月报")
    assert wk.preferences(db, "xx", "生成周报")
    try:
        act("forget", id=m["id"], rev=m["rev"])
    except ValueError:
        pass
    else:
        raise AssertionError
    act("forget", id=m["id"], rev=web.memory_rev(db, m["id"]))
    assert not wk.preferences(db, "xx", "生成周报")
    key = "Codex/example"
    doc = act("detail", key=key, local=True)
    act("edit_skill", key=key, rev=doc["rev"], body=doc["body"] + " 2")
    assert fixture.read_text().strip().endswith("2")
    doc = act("detail", key=key, local=True)
    act("import", source=key, key="skill/example", rev=doc["rev"])
    act("save", key="rule/global", body="示例规范")
    act("save", key="workflow/test", body="测试步骤")
    act("setting", key="mode", body="light")
    act("setting", key="device_alias", body="lab")
    act("setting", key="device_share", body="1")
    box = z.Fernet(z.Fernet.generate_key())
    remote = Fake()
    home = wk.HOME
    cap.reconcile(db, home, remote, box)
    wk.HOME = root / "b"
    other = wk.open_db()
    cap.reconcile(other, wk.HOME, remote, box)
    assert json.loads(z.cfg(other, "peer_list"))[0]["alias"] == "lab"
    assert len(web.state(other)["assets"]) == 3
    act("setting", key="device_share", body="0")
    cap.reconcile(db, home, remote, box)
    cap.reconcile(other, wk.HOME, remote, box)
    assert json.loads(z.cfg(other, "peer_list")) == []
    other.close()
    wk.HOME = home
    db.close()
    e = {"days": {"day": {}}, "last": None}
    from collections import Counter

    e["days"]["day"] = Counter()
    sample = dict(
        type="event_msg",
        payload=dict(
            type="token_count",
            info=dict(
                total_token_usage={"total_tokens": 21},
                last_token_usage=dict(input_tokens=17, output_tokens=4, cached_input_tokens=11),
            ),
        ),
    )
    for _ in range(2):
        web.METER.account(e, "day", sample)
    assert e["days"]["day"]["calls"] == 1 and e["days"]["day"]["input"] == 17
    server = web.server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = "http://" + server.authority
        for origin, token, ok in [
            (url, "wrong", False),
            ("http://example.com", web.TOKEN, False),
            (url, web.TOKEN, True),
        ]:
            req = urllib.request.Request(
                url + "/api", data=b'{"op":"state"}', headers={"Origin": origin, "X-WorkKit": token}
            )
            try:
                with urllib.request.urlopen(req) as resp:
                    assert ok and len(json.load(resp)["assets"]) == 3
            except urllib.error.HTTPError as ex:
                assert not ok and ex.code == 403
    finally:
        server.shutdown()
        server.server_close()
    print(
        "PASS memory/index, edit protection, skill backup, capability sync, device privacy, token accounting, request guards"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        test(Path(t))

with tempfile.TemporaryDirectory() as temp:
    wk.HOME = Path(temp)
    db = wk.open_db()
    for n in range(55):
        wk.save(db, "abcdef", "one", "待办", "中文%_第" + str(n))
    wk.save(db, "global", "policy", "pref", "English")
    args = dict(scope="abc", category="任务", query="中文%_", page=2)
    found = web.search_memories(db, args)
    assert found["total"] == 55 and len(found["rows"]) == 25 and found["more"]
    assert found["rows"][0]["body"] == "中文%_第29"
    assert web.search_memories(db, dict(query="ENGLISH", scope="全局"))["total"] == 1
    assert not web.search_memories(db, dict(query="%' OR 1=1"))["rows"]
    db.close()
with tempfile.TemporaryDirectory() as temp:
    wk.HOME = Path(temp)
    db = wk.open_db()
    scope = wk.directory_id(temp)
    db.execute("insert into projects values('demo',?)", (scope,))
    for i in range(16):
        wk.handle(
            db,
            dict(
                cwd=temp,
                session_id="a",
                hook_event_name="UserPromptSubmit",
                prompt=f"新建任务：任务{i}\n下一步：操作{i}",
            ),
        )
    result = web.task_page(db, dict(query="demo"))
    assert result["more"] and result["rows"][0]["next"] == "操作15"
    assert len(web.task_page(db, dict(page=2))["rows"]) == 1
    assert not web.task_page(db, dict(mode="归档"))["rows"]
    db.close()
print("PASS dashboard tasks")
with tempfile.TemporaryDirectory() as temp:
    wk.HOME = Path(temp)
    db = wk.open_db()
    msg = dict(cwd=temp, session_id="s", hook_event_name="UserPromptSubmit")
    wk.handle(
        db, dict(msg, prompt="新建任务：审阅\n" + "\n".join(f"待办：工作{i}" for i in range(12)))
    )
    row = web.task_page(db, {})["rows"][0]
    first = web.task_detail(db, row)
    assert first["more"] and len(first["notes"]) == 10
    assert len(web.task_detail(db, dict(row, page=2))["notes"]) == 2
    wk.handle(db, dict(msg, prompt="归档任务 " + row["id"]))
    assert web.task_detail(db, row)["archived"]
    db.close()
print("PASS workspace detail")

with tempfile.TemporaryDirectory() as temp:
    wk.HOME = Path(temp)
    db = wk.open_db()
    web.flows.setup(db)
    key = web.flows.start(
        db,
        dict(
            name="工作",
            rules="核对",
            steps=["第一项", dict(id="next", text="第二项", needs=["step-1"])],
        ),
    )["id"]

    def step(action, rev, body="说明", confirmed=False):
        return web.action(
            db,
            dict(
                op="flow-action",
                key=key,
                action=action,
                revision=rev,
                body=body,
                confirmed=confirmed,
            ),
        )

    assert step("done", 0)["revision"] == 1
    detail = web.action(db, dict(op="flow-detail", key=key))
    assert detail["inputs"] == {"step-1": "说明"} and detail["rules"] == "核对"
    for args in [("done", 0), ("cancel", 1), ("done", 1, "密码"), ("shell", 1)]:
        try:
            step(*args)
        except ValueError:
            pass
        else:
            raise AssertionError(args)
    assert step("cancel", 1, confirmed=True)["state"] == "cancelled"
    db.close()
print("PASS dashboard flow controls")

with tempfile.TemporaryDirectory() as temp:
    wk.HOME = Path(temp)
    db = wk.open_db()
    web.flows.setup(db)
    assert web.builtin_flows() == {
        p.stem: json.loads(p.read_bytes()) for p in Path("examples").glob("*.json")
    }

    def draft(source, key="", body=""):
        return web.action(db, dict(op="flow-preview", source=source, key=key, body=body))

    def launch(item):
        return web.action(db, dict(op="flow-start", key=item["token"]))["id"]

    record = draft("builtin", "weekly")
    assert not web.flows.recent(db)
    key = launch(record)
    again = draft("repeat", key)
    assert again["steps"] == record["steps"]
    assert key != launch(again)
    for fn in (
        lambda: launch(record),
        lambda: draft("builtin", "../other"),
        lambda: draft("paste", body='{"name":"x","steps":["密码"]}'),
    ):
        try:
            fn()
        except ValueError:
            pass
        else:
            raise AssertionError("bad draft accepted")
    record = draft("paste", body=json.dumps(dict(name="草稿", steps=["确认"])))
    assert web.flows.show(db, launch(record))["name"] == "草稿"
    db.close()
print("PASS template preview and one-use launch")
with tempfile.TemporaryDirectory() as temp:
    from workkit_app.application import workspace_data as wd

    wk.HOME = Path(temp)
    db = wk.open_db()
    with db:
        db.execute("insert into projects values('work','scope')")
    web.action(db, dict(op="memory", scope="scope", body="周报明确列出数据"))
    item = web.search_memories(db, {})["rows"][0]
    assert wk.preferences(db, "scope", "周报") and not wk.preferences(db, "other", "周报")

    def mute(m, value):
        web.action(db, dict(op="memory", id=m["id"], body=m["body"], rev=m["rev"], muted=value))

    mute(item, True)
    assert not wk.preferences(db, "scope", "周报") and not wk.preferences(db, "scope", "记忆")
    assert not wd.read_context(db, "scope", dict(op="preferences", query="周报"))["items"]
    try:
        mute(item, True)
    except ValueError:
        pass
    else:
        raise AssertionError("stale memory state")
    mute(web.search_memories(db, {})["rows"][0], False)
    assert wk.preferences(db, "scope", "周报")
    db.close()
print("PASS project memory pause and restore")
