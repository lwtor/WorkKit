import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from workkit_app.application import flows
from workkit_app.interfaces import flow_cli

with TemporaryDirectory() as tmp:
    path = Path(tmp) / "state.sqlite"
    db = sqlite3.connect(path)
    flows.setup(db)
    for bad in ({}, {"name": "a", "steps": []}, {"name": "b", "steps": [{"run": "ls"}]}):
        try:
            flows.start(db, bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    spec = dict(name="测试", rules="先检查", steps=["一", "二"])
    first = flows.start(db, spec)
    key = first["id"]
    spec["steps"].clear()
    db.close()
    db = sqlite3.connect(path)
    flows.setup(db)
    assert flows.show(db, key) == first
    assert flows.recent(db)[0]["current"] == "一"
    db.close()
    db = sqlite3.connect(path)

    def reject(rev, op):
        try:
            flows.advance(db, key, rev, op, "错误操作")
        except ValueError:
            return
        raise AssertionError(op)

    assert flows.advance(db, key, 0, "wait", "缺凭据")["state"] == "waiting"
    reject(1, "done")
    db.close()
    db = sqlite3.connect(path)
    assert flows.advance(db, key, 1, "resume", "已确认")["current"] == "一"
    assert flows.advance(db, key, 2, "done", "通过")["current"] == "二"
    reject(2, "done")
    result = flows.advance(db, key, 3, "done", "已交接")
    assert result["state"] == "completed" and result["current"] is None
    assert [e["step"] for e in result["history"]] == [1, 1, 1, 2]
    reject(4, "cancel")
    key = flows.start(db, first["spec"])["id"]
    assert flows.advance(db, key, 0, "cancel", "撤销")["state"] == "cancelled"
    reject(1, "resume")
    db.close()
print("PASS flows")
db = sqlite3.connect(":memory:")
flows.setup(db)
for i in range(18):
    flows.start(db, dict(name=str(i), steps=["test"]))
key = flows.start(db, dict(name="last", steps=["test"]))["id"]
flows.advance(db, key, 0, "done", "note")
groups = flows.overview(db)
assert len(groups["open"]) == 15 and groups["closed"][0]["last"] == "note"
db.close()

import json

definition = json.loads(Path("examples/release.json").read_text(encoding="utf8"))
db = sqlite3.connect(":memory:")
flows.setup(db)
item = flows.start(db, definition)
assert item["step_id"] == "scope" and item["needs"] == []
item = flows.advance(db, item["id"], 0, "done", "确认")
assert item["current"] == definition["steps"][1]["text"] and item["needs"] == ["scope"]
for step in (
    dict(id="a", text="重复"),
    dict(id="b", text="引用未出现", needs=["c"]),
    dict(id="b", text="重复引用", needs=["a", "a"]),
    dict(id="b", text="命令", run="x"),
):
    try:
        flows.start(db, dict(name="bad", steps=[dict(id="a", text="一"), step]))
    except ValueError:
        pass
    else:
        raise AssertionError(step)
assert len(flows.recent(db)) == 1
db.close()
print("PASS validated dependencies")
import os
import subprocess
import sys

with TemporaryDirectory() as tmp:
    home = Path(tmp) / "absent"
    preview = json.loads(
        subprocess.check_output(
            [sys.executable, "-I", "-B", "kit.py", "flow", "preview", "examples/release.json"],
            env=dict(os.environ, WORKKIT_HOME=str(home)),
        )
    )
    assert preview == definition or preview["steps"][0]["needs"] == []
    assert not home.exists()
db = sqlite3.connect(":memory:")
flows.setup(db)
key = flows.start(db, definition)["id"]
for rev, text in enumerate(("变更范围", "测试结果", "评审结论")):
    flows.advance(db, key, rev, "done", text)
ctx = flows.context(db, key)
assert ctx["inputs"] == {"review": "评审结论"} and ctx["rules"] == definition["rules"]
assert "history" not in ctx and "测试结果" not in str(ctx)
with db:
    db.execute("delete from run_log where revision=3")
try:
    flows.advance(db, key, 3, "done", "交接")
except ValueError:
    assert flows.show(db, key)["revision"] == 3
else:
    raise AssertionError("missing output")
db.close()
print("PASS preview + selective context")
with TemporaryDirectory() as tmp:
    db = sqlite3.connect(":memory:")
    flows.setup(db)
    key = flows.start(db, definition)["id"]
    flows.advance(db, key, 0, "done", "<script>\n" + "结果" * 140)
    out = str(Path(tmp) / "notes.md")
    flows.export_run(db, key, out)
    report = Path(out).read_text(encoding="utf8")
    assert "<details>" in report and "&lt;script&gt;" in report and "<script>" not in report
    assert "1/4" in report and "结果" * 140 in report
    try:
        flows.export_run(db, key, out)
    except FileExistsError:
        pass
    else:
        raise AssertionError("overwrite")
    db.close()
print("PASS handoff")

db = sqlite3.connect(":memory:")
flows.setup(db)
key = flows.start(db, definition)["id"]
flows.advance(db, key, 0, "done", "不要复制的历史")
original = flows.advance(db, key, 1, "wait", "旧阻塞")
fresh = flows.repeat(db, key)
assert fresh["id"] != key and fresh["state"] == "active" and fresh["revision"] == 0
assert fresh["spec"] == original["spec"] and fresh["history"] == []
assert "旧阻塞" not in str(fresh) and "不要复制的历史" not in str(fresh)
assert flows.show(db, key) == original
db.close()
print("PASS repeat fresh run")
from types import SimpleNamespace

from workkit_app.application import sessions as wk

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    wk.HOME = root / "state"
    path = root / "one.json"
    path.write_text(json.dumps(definition))

    def template(op, token=None):
        args = SimpleNamespace(operation=op, folder=root, name=definition["name"], token=token)
        return flow_cli.template_action(args, wk)

    info = template("show")
    assert len(template("list")) == 1 and not wk.HOME.exists()
    path.write_text(json.dumps(dict(definition, rules="调整")))
    try:
        template("start", info["token"])
    except ValueError:
        assert not wk.HOME.exists()
    else:
        raise AssertionError("stale template")
    assert template("start", template("show")["token"])["spec"]["rules"] == "调整"
    (root / "two.json").write_text(json.dumps(definition))
    try:
        template("list")
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate template")
print("PASS local template catalog")

db = sqlite3.connect(":memory:")
flows.setup(db)
catalog = flows.templates("examples")
assert {"周报整理", "项目交接", "版本评审与交接"} <= set(catalog)
for entry in catalog.values():
    item = flows.start(db, entry["spec"])
    key = item["id"]
    outputs = {}
    for step in flows.validate(entry["spec"]):
        ctx = flows.context(db, key)
        assert ctx["inputs"] == {name: outputs[name] for name in step["needs"]}
        if step["needs"]:
            item = flows.advance(db, key, item["revision"], "wait", "尚未核对")
            item = flows.advance(db, key, item["revision"], "resume", "核对完成")
            assert flows.context(db, key)["inputs"] == ctx["inputs"]
        outputs[step["id"]] = "已核对 " + step["id"]
        item = flows.advance(db, key, item["revision"], "done", outputs[step["id"]])
    assert item["state"] == "completed"
db.close()
print("PASS complete template walkthroughs")

db = sqlite3.connect(":memory:")
flows.setup(db)
one = dict(name="办公", steps=["核对"])
key = flows.start(db, one)["id"]
for rev, act in enumerate(["wait", "resume", "wait", "resume", "done"]):
    flows.advance(db, key, rev, act, "不显示该正文")
copy = flows.repeat(db, key)
flows.advance(db, copy["id"], 0, "cancel", "不显示该正文")
flows.start(db, dict(name="办公", steps=["核对"], rules="不同的规则"))
summary = flows.insights(db)
assert len(summary["groups"]) == 2 and "不显示该正文" not in str(summary)
row = next(r for r in summary["groups"] if r["total"] == 2)
assert row["completed"] == row["cancelled"] == 1
assert row["hotspots"] == [dict(step="step-1", runs=1, events=2)]
assert row["waits"] == 2 and row["waiting"] == 0
db.close()
print("PASS procedure analysis per template revision")
