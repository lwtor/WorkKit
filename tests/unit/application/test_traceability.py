import json

import pytest

from workkit_app.application import traceability as t


@pytest.fixture
def index(db, monkeypatch):
    t.learn.setup(db)
    with db:
        db.execute("insert into repo_heads values('s','r','v1',1,'demo','[]')")
        db.executemany(
            "insert into repo_files values('s','r',?,?,?,'')",
            [("a.py", "a", "源码"), ("tests/t.py", "b", "验证")],
        )
        t.learn.write(
            db, t.RUN + "s", dict(repo="r", revision="v1", cases={"tests/t.py::test_a": 0})
        )
    monkeypatch.setattr(t, "assigned", lambda *_: {"key"})
    monkeypatch.setattr(
        t,
        "history",
        lambda *args: [dict(key="key", at="today", turn=1, text="导出时默认开启隐私保护")],
    )
    monkeypatch.setattr(
        t.codex_summary,
        "complete",
        lambda *_: (
            "导出｜保护隐私｜新增｜1｜1,99｜1,42｜核对范围",
            dict(input_tokens=8, cached_input_tokens=4, output_tokens=2),
            "",
        ),
    )
    return db


def test_case_evidence(index, workspace, monkeypatch):
    assert "1 项" in t.build(index, workspace, "s")
    assert "复用" in t.build(index, workspace, "s")
    assert t.learn.today(index) == 10

    def item():
        return t.view(index, workspace, "s")["items"][0]

    assert item()["status"] == "相关测试通过"
    assert item()["paths"] == ["a.py"]
    with index:
        index.execute("update repo_heads set revision='v2'")
    assert item()["status"] == "待验证"
    with index:
        index.execute("update repo_files set blob='new' where path='a.py'")
    assert item()["status"] == "关联文件变化"
    monkeypatch.setattr(t, "assigned", lambda *_: set())
    assert not t.view(index, workspace, "s")["items"]
    assert not t.view(index, workspace, "other")["items"]


def test_zero_budget(index, workspace):
    t.learn.configure(index, dict(budget=0))
    assert "预算" in t.build(index, workspace, "s")
    assert not t.learn.today(index)


def test_mixed_results(tmp_path):
    path = tmp_path / "output.xml"
    path.write_text(
        '<testsuite><testcase classname="tests.t" name="test_a[1]"/><testcase classname="tests.t" name="test_a[2]"><failure/></testcase><testcase classname="tests.t" name="test_b"><skipped/></testcase></testsuite>'
    )
    assert t.case_results(path, {"tests/t.py": ("b", "验证", "")}) == {
        "tests/t.py::test_a": 2,
        "tests/t.py::test_b": 1,
    }


def test_source_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(t, "assigned", lambda *_: {"main", "child"})

    def log(key):
        path = tmp_path / key
        values = [dict(payload=dict(parent_thread_id="p" if key == "child" else ""))]
        for text in [
            "不要记录这条临时信息以及其他信息",
            "导出时默认开启隐私保护",
            "导出时默认开启隐私保护",
        ]:
            values.append(dict(type="event_msg", payload=dict(type="user_message", message=text)))
        path.write_text("".join(json.dumps(x) + chr(10) for x in values))
        return dict(key=key), path, ""

    monkeypatch.setattr(t, "lookup", lambda *_: [log("main"), log("child")])
    rows = t.history(None, tmp_path, "s")
    assert len(rows) == 1 and rows[0]["key"] == "main"


def test_current_agent_reuses_checked_evidence(index, workspace, monkeypatch):
    t.learn.configure(index, dict(budget=0))
    monkeypatch.setattr(t.codex_summary, "complete", lambda *_: pytest.fail("unexpected model run"))
    packet = t.build(index, workspace, "s", packet=True)
    response = (
        packet.splitlines()[0] + chr(10) + "导出｜保护隐私｜新增｜1｜1｜1｜核对范围｜存在导出入口"
    )
    assert "拒绝" in t.build(index, workspace, "s", response="bad" + response)
    assert "1 项" in t.build(index, workspace, "s", response=response)
    assert t.view(index, workspace, "s")["agent"]
    assert t.learn.today(index) == 0

    update = response.replace("保护隐私", "导出时隐藏个人数据")
    assert "1 项" in t.build(index, workspace, "s", response=update)
    assert t.view(index, workspace, "s")["items"][0]["past"][0]["goal"] == "保护隐私"
