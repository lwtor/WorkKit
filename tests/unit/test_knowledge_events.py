import sqlite3

import pytest

from workkit_app.application.knowledge_events import append, history, render


def test_protocol_replay():
    db = sqlite3.connect(":memory:")
    db.execute("create table sync_config(key text primary key,value text)")
    db.execute("begin immediate")
    first = dict(
        id="1",
        entity="test",
        project="a",
        kind="验证",
        agent="runner",
        device="one",
        base=0,
        commit="abc",
        title="测试",
        summary="检查",
        op="create",
        visibility="local",
        evidence=["report"],
        result="失败",
    )
    second = dict(first, id="2", base=1, op="update", result="通过")
    assert append(db, "a", second) == "pending"
    assert append(db, "a", first) == "applied"
    assert append(db, "a", first) == "duplicate"
    assert append(db, "a", dict(first, result="通过")) == "conflict"
    assert append(db, "a", second) == "applied"
    assert append(db, "a", dict(second, id="3")) == "conflict"
    with pytest.raises(ValueError):
        append(db, "b", first)
    assert not history(db, "b", "test")
    for view in ("summary", "read", "full"):
        assert [render(e, view)["result"] for e in history(db, "a", "test")] == ["失败", "通过"]
    assert append(db, "a", dict(second, id="4", base=2, op="retire")) == "applied"
    assert append(db, "a", dict(second, id="5", base=3)) == "conflict"
    for kind in ("需求", "实现", "决策", "问题", "经验"):
        item = dict(
            first, kind=kind, entity=kind, id=kind, links=[dict(relation="关联", target="test")]
        )
        with pytest.raises(ValueError):
            append(db, "a", item)
        del item["result"]
        assert append(db, "a", item) == "applied"
