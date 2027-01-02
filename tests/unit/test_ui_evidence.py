import json

from workkit_app.application import repo_knowledge, wiki
from workkit_app.infrastructure.ui_evidence import extract_bindings, state_writes


def test_counts_and_errors_follow_index(db):
    screen = "list/ItemScreen.kt"
    model = "list/ItemViewModel.kt"
    source = """
title = { Text("商品") }
Text("可选 ${state.items.size}")
Text("已购 ${state.orders.size}")
// Text("隐藏 ${state.hidden.size}")
Text("令牌 ${state.token.size}")
is Store.Timeout -> "商品加载超时。"
"""
    data = extract_bindings(source)
    assert len(data["counts"]) == 2
    writes = state_writes("it.copy(items = result.values)")
    with db:
        db.execute("insert into repo_heads values('a','r','v1',1,'demo','[]')")
        for path in (screen, model):
            db.execute("insert into repo_files values('a','r',?,'b','源码','')", (path,))
        db.execute(
            "insert into sync_config values('local.bindings1.a.r',?)",
            (json.dumps({screen: data, model: dict(writes=writes)}),),
        )
        wiki.update_local(db, "a")
        hits = repo_knowledge.lookup(db, "a", "商品加载超时")
        assert "Store.Timeout" in hits[0]
        counts = repo_knowledge.lookup(db, "a", "怎么只有 15 个品")
        assert "state.orders" in counts[0] and "ItemViewModel.kt:1" in counts[0]
        db.execute("update sync_config set value='{}' where key='local.bindings1.a.r'")
        wiki.update_local(db, "a")
        assert not repo_knowledge.lookup(db, "a", "商品加载超时")
        assert any(x.get("binding") and x["stale"] for x in wiki.reader_pages(db, "a"))


def test_ambiguous_count_does_not_leak_across_functions():
    assert not extract_bindings(
        'title = { Text("订单") }\nfun next() { Text("数量 ${data.size}") }'
    )
