import pytest

from workkit_app.application.records import change_memory, search_memories


def test_stale_edit_and_index_consistency(db):
    with db:
        change_memory(db, {"op": "memory", "body": "测试项目默认离线"})
    row = search_memories(db, {"query": "离线"})["rows"][0]
    update = {
        "op": "memory",
        "id": row["id"],
        "rev": row["rev"],
        "body": "报告包含结果",
        "muted": True,
    }
    with db:
        change_memory(db, update)
    with pytest.raises(ValueError), db:
        change_memory(db, {**update, "body": "过期写入"})
    assert not search_memories(db, {"query": "离线"})["total"]
    assert search_memories(db, {"query": "报告"})["rows"][0]["muted"]
    assert not db.execute("select 1 from terms where word='离线'").fetchone()


def test_paused_filter(db):
    with db:
        change_memory(db, {"op": "memory", "body": "默认先写结果"})
    row = search_memories(db, {})["rows"][0]
    for muted in (True, False):
        with db:
            change_memory(db, {**row, "op": "memory", "muted": muted})
        assert search_memories(db, {"category": "已暂停"})["total"] == int(muted)
        row = search_memories(db, {})["rows"][0]
