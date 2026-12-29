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


def test_reader_is_scoped_and_idempotent():
    from contextlib import closing

    from workkit_app.application import sessions, wiki

    with closing(sessions.open_db()) as db:
        with db:
            db.execute("insert into repo_heads values('p','repo','rev',1,'name','[]')")
            db.execute("insert into repo_files values('p','repo','a/src.dart','b','源码','entry')")
            db.execute(
                "insert into events(scope,sid,kind,body) values('p','manual:title','项目知识','决策·标题：正文')"
            )
            assert wiki.update_local(db, "p") == 2
            assert not wiki.update_local(db, "p")
        assert wiki.reader_pages(db, "other") == []
        pages = wiki.reader_pages(db, "p")
        assert {p["group"] for p in pages} == {"会话沉淀", "源码目录"}
        assert not wiki.pages_for(db, "p")
        writes = db.total_changes
        assert len(wiki.shelf(db, "p")["chapters"]) == 2
        assert wiki.shelf(db, "other")["chapters"] == []
        assert db.total_changes == writes
        with db:
            db.execute("update knowledge_status set active=0")
        assert [p["group"] for p in wiki.shelf(db, "p")["chapters"]] == ["源码目录"]
        assert [p["group"] for p in wiki.reader_pages(db, "p")] == ["源码目录"]


def test_reader_retains_original_fingerprint_across_revisions():
    from workkit_app.application.wiki import previous_chapters

    old = {
        "repo": "r",
        "pages": [
            dict(id="reader:r:overview:a", entries=[dict(path="a", blob="base")], version="base")
        ],
    }
    assert not list(previous_chapters(old, "other", {}))
    for files, stale in [
        ({"a": ("next", "changed")}, True),
        ({}, True),
        ({"a": ("base", "")}, False),
    ]:
        old["pages"] = list(previous_chapters(old, "r", files))
        page = old["pages"][0]
        assert page["historical"] and page["stale"] is stale
        assert page["version"] == "base" and page["entries"][0]["blob"] == "base"


def test_explicit_index_publishes_shelf_even_on_unchanged_head(monkeypatch, tmp_path):
    from contextlib import closing
    from types import SimpleNamespace

    from workkit_app.application import repo_knowledge, sessions, wiki, workspace_data

    with closing(sessions.open_db()) as db:
        with db:
            db.execute("insert into repo_heads values('p','repo','rev',1,'name','[]')")
            db.execute("insert into repo_files values('p','repo','a/src.dart','b','源码','entry')")
        monkeypatch.setattr(repo_knowledge, "refresh", lambda *a, **kw: dict(revision="rev"))
        args = SimpleNamespace(operation="index", directory=tmp_path)
        wk = SimpleNamespace(project_scope=lambda db, directory: "p")
        assert not wiki.shelf(db, "p")["chapters"]
        workspace_data.project_action(db, args, wk)
        assert wiki.shelf(db, "p")["chapters"][0]["group"] == "源码目录"
