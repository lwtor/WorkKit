import json
import os
import time

import pytest

from workkit_app.application import learning as l
from workkit_app.infrastructure.learning_input import clean


def record(home, txt, append=False):
    path = home / "sessions/2026/12/27/one.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if append else "w", encoding="utf8") as stream:
        if not append:
            print(
                json.dumps(dict(type="session_meta", payload=dict(id="unit", cwd=str(home)))),
                file=stream,
            )
        print(
            json.dumps(dict(type="event_msg", payload=dict(type="user_message", message=txt))),
            file=stream,
        )
    return path


def fake(batch, model):
    rows = [
        dict(
            id=x["id"],
            source=x["evidence"][0][0],
            category="构建",
            summary="处理构建",
            knowledge="保留离线能力",
            preference="以后优先本地构建",
        )
        for x in batch
    ]
    return rows, dict(input_tokens=800, cached_input_tokens=100, output_tokens=50), ""


def test_learn_pipeline(db, workspace, monkeypatch):
    monkeypatch.setattr(l.adapter, "run", fake)
    record(workspace, "以后优先本地构建，保留离线能力")
    assert l.scan(db, workspace, True)["queued"] == 1
    assert l.scan(db, workspace, True)["queued"] == 0
    assert not l.snapshot(db)["config"]["enabled"]
    assert l.process(db, workspace, "worker") == "未启用"
    l.configure(db, dict(budget=0))
    assert "预算" in l.process(db, workspace, "run")
    assert l.today(db) == 0
    l.configure(db, dict(budget=30000))
    l.process(db, workspace, "run")
    snap = l.snapshot(db)
    assert snap["spent"] == 850 and snap["runs"][0]["cached"] == 100
    j = snap["jobs"][0]
    assert j["state"] == "local"
    # Simulate a legacy queue record with an explicit manual binding.
    with db:
        db.execute("update learn_queue set state='review'")
    assert not db.execute("select 1 from events").fetchone()
    req = dict(
        id=j["id"],
        choice="accept",
        scope="new",
        label="示例应用",
        fields=dict(
            knowledge="保留离线能力",
            preference="以后优先本地构建",
            next="检查构建",
            summary="构建检查",
        ),
    )
    l.decide(db, workspace, req)
    scope = l.wk.session_scope(db, str(workspace), "unit")
    assert scope != j["scope"]
    assert (
        db.execute(
            "select count(*) from events where scope=? and kind in ('项目知识','待办','pref')",
            (scope,),
        ).fetchone()[0]
        == 3
    )
    with pytest.raises(ValueError):
        l.decide(db, workspace, req)
    record(workspace, "以后优先本地构建，保留离线能力", True)
    assert l.scan(db, workspace, True)["queued"] == 0
    path = record(workspace, "需要支持另一种测试策略", True)
    l.configure(db, dict(enabled=True, allow=[scope], budget=30000))
    assert l.scan(db, workspace)["queued"] == 0
    t = time.time() - 2000
    os.utime(path, (t, t))
    assert l.scan(db, workspace)["queued"] == 1

    def named(batch, model):
        results, usage, error = fake(batch, model)
        results[0]["project"] = "示例应用"
        return results, usage, error

    monkeypatch.setattr(l.adapter, "run", named)
    l.process(db, workspace, "worker")
    assert db.execute("select count(*) from learn_queue where state='accepted'").fetchone()[0] == 2
    assert l.auto_merge(db, workspace) == 0
    assert db.execute("select count(*) from events where kind='pref'").fetchone()[0] == 1


def test_redaction_and_grounding():
    assert not clean("请不要记录这个偏好")
    assert not clean("我的密码是这个")
    assert "example.org" not in clean("建议阅读 https://example.org")
    assert l.clean_result(dict(source="bad", summary="主张"), [["ok", "用户", "决定"]]) is None


def test_failure_retains_job(db, workspace, monkeypatch):
    record(workspace, "要求每次完成工作后先验证")
    l.scan(db, workspace, True)
    monkeypatch.setattr(l.adapter, "run", lambda *_: ([], {}, "调用失败"))
    l.process(db, workspace, "run")
    job = l.snapshot(db)["jobs"][0]
    assert job["state"] == "failed"
    l.decide(db, workspace, dict(id=job["id"], choice="retry"))
    assert l.snapshot(db)["jobs"][0]["state"] == "pending"


def test_legacy_queue_without_model(db, workspace, monkeypatch):
    record(workspace, "以后优先本地构建，保留离线能力")
    l.scan(db, workspace, True)
    monkeypatch.setattr(l.adapter, "run", fake)
    l.execute(db, manual=True)
    spent = l.today(db)
    assert "本地自动合入" in l.process(db, workspace, "worker")
    assert not db.execute("select 1 from learn_queue where state='review'").fetchone()
    assert l.today(db) == spent
    assert l.process(db, workspace, "worker") == "未启用"

    with db:
        db.execute("insert or replace into sync_config values('local.session.project.test','new')")
    assert "本地自动合入" in l.process(db, workspace, "worker")
    assert l.today(db) == spent


def test_budget_changed_before_dispatch(db, workspace, monkeypatch):
    record(workspace, "以后优先本地构建，保留离线能力")
    l.scan(db, workspace, True)
    initial = l.options(db)
    configs = iter([initial, dict(initial, budget=0)])
    monkeypatch.setattr(l, "options", lambda db: next(configs))
    monkeypatch.setattr(l.adapter, "run", lambda *_: pytest.fail("budget changed"))
    assert l.execute(db, manual=True) == l.SESSION_WAIT
    assert db.execute("select state from learn_queue").fetchone() == ("pending",)


def test_isolated_batch_and_revocation(db, workspace, monkeypatch):
    record(workspace, "以后优先本地构建，保留离线能力")
    l.scan(db, workspace, True)
    a, b = "a" * 64, "b" * 64
    with db:
        db.execute("update learn_queue set scope=?,name='first'", (a,))
        db.execute(
            "insert into learn_queue select 'other',k,?,'second',at-1,items,state,result,children,peer from learn_queue",
            (b,),
        )
    l.configure(db, dict(enabled=True, allow=[a, b], budget=30000))
    monkeypatch.setattr(l.project_portrait, "enabled", lambda *_: True)

    def revoke(batch, model):
        assert [x["hint"] for x in batch] == ["first"]
        l.configure(db, dict(enabled=True, allow=[b], budget=30000))
        return fake(batch, model)

    monkeypatch.setattr(l.adapter, "run", revoke)
    l.execute(db)
    assert l.today(db) == 850
    assert (
        db.execute(
            "select count(*) from learn_queue where state='pending' and result='{}'"
        ).fetchone()[0]
        == 2
    )
