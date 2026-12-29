import json
import sqlite3

import pytest

from workkit_app.application import wiki


def example(monkeypatch):
    monkeypatch.setattr(wiki, "git", lambda *args: b"def watch(): pass")
    return wiki.compile_pages(
        None,
        {"demo.py": ("b", "", "")},
        [
            dict(
                id="one",
                title="启动恢复",
                summary="守护进程",
                detail="异常退出后重启",
                aliases="后台",
                refs=["demo.py::watch"],
                reviewed=True,
            )
        ],
    )[0]


def test_wiki_lookup(monkeypatch):
    page = dict(example(monkeypatch), stale=False)
    assert wiki.search([page], "WATCH()")[0]["id"] == "one"
    assert "demo.py::watch:1" in wiki.context([page], "后台怎么重启")[0]
    assert not wiki.context([page], "你好")
    assert not wiki.context([dict(page, stale=True)], "watch")
    assert "异常退出" not in wiki.context([dict(page, reviewed=False)], "watch")[0]
    assert "启动恢复" in wiki.context([page], "", True)[0]


def test_wiki_scope_and_changes(monkeypatch):
    db = sqlite3.connect(":memory:")
    db.executescript("""
    create table sync_config(key,value);
    create table repo_heads(scope,repo);
    create table repo_files(scope,repo,path,blob);
    insert into repo_heads values('a','repo');
    insert into repo_files values('a','repo','demo.py','b');
    """)
    db.execute(
        "insert into sync_config values(?,?)",
        (wiki.KEY + "a", json.dumps(dict(repo="repo", rev="aaa", pages=[example(monkeypatch)]))),
    )
    assert not wiki.pages_for(db, "other")
    assert not wiki.pages_for(db, "a")[0]["stale"]
    db.execute("delete from repo_files")
    assert wiki.pages_for(db, "a")[0]["stale"]
    db.execute("insert into repo_heads values('a','other')")
    assert not wiki.pages_for(db, "a")
    db.close()


def test_wiki_missing_ref(monkeypatch):
    example(monkeypatch)
    with pytest.raises(ValueError):
        wiki.compile_pages(None, {"demo.py": ("b", "", "")}, [dict(refs=["demo.py::oops"])])
    assert wiki.symbols("demo.js", "async function run() {}") == {"run": 1}
