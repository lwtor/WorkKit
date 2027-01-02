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
    data["consumers"] = [["available", "商品", 12]]
    writes = state_writes("it.copy(items = result.values)")
    with db:
        db.execute("insert into repo_heads values('a','r','v1',1,'demo','[]')")
        for path in (screen, model):
            db.execute("insert into repo_files values('a','r',?,'b','源码','')", (path,))
        db.execute(
            "insert into sync_config values('local.bindings2.a.r',?)",
            (
                json.dumps(
                    {
                        screen: data,
                        model: dict(
                            writes=writes,
                            filters=[["available", "SEARCH", "store.installed", 1, 3]],
                        ),
                    }
                ),
            ),
        )
        wiki.update_local(db, "a")
        hits = repo_knowledge.lookup(db, "a", "商品加载超时")
        assert "Store.Timeout" in hits[0]
        assert "筛选规则" in repo_knowledge.lookup(db, "a", "商品怎么搜不到")[0]
        counts = repo_knowledge.lookup(db, "a", "怎么只有 15 个品")
        assert "state.orders" in counts[0] and "ItemViewModel.kt:1" in counts[0]
        db.execute("update sync_config set value='{}' where key='local.bindings2.a.r'")
        wiki.update_local(db, "a")
        assert not repo_knowledge.lookup(db, "a", "商品加载超时")
        assert any(x.get("binding") and x["stale"] for x in wiki.reader_pages(db, "a"))


def test_ambiguous_count_does_not_leak_across_functions():
    assert not extract_bindings(
        'title = { Text("订单") }\nfun next() { Text("数量 ${data.size}") }'
    )


def test_linked_selection_requires_complete_gate_and_unique_provider():
    from workkit_app.application.selection_pages import pages
    from workkit_app.infrastructure.selection_evidence import extract_selection

    provider = """
fun available(): List<Item> = pick(Action.EXPORT)
fun pick(mode: Action): List<Item> {
    val items = runCatching { store.installed() }.getOrDefault(emptyList())
    val result = coroutineScope {
        items.map { item -> async {
            item.takeIf { it.enabled && probe(it).let { r -> r is Reply.Success && r.value.supports(mode) } }
        } }.awaitAll().filterNotNull()
    }
    return result
}
"""
    consumer = 'runCatching { api.available() }.onSuccess { show(it) }.onFailure { message = "无法读取插件列表。" }'
    assert not extract_selection(provider.replace("it.enabled && ", ""))
    assert not extract_selection(consumer.replace(".onFailure", "// .onFailure"))
    bindings = {"Data.kt": extract_selection(provider), "Screen.kt": extract_selection(consumer)}
    files = {p: ("b", "") for p in [*bindings, "Other.kt"]}
    rows = list(pages("r", "rev", bindings, files))
    assert len(rows) == 1 and rows[0]["selection"] == "导出"
    bindings["Other.kt"] = bindings["Data.kt"]
    assert not list(pages("r", "rev", bindings, files))
