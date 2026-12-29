import json
from contextlib import closing

from workkit_app.application import chapter_refresh as cr
from workkit_app.application import knowledge_events as ev
from workkit_app.application import learning, sessions, wiki


def test_authorized_revision_and_history():
    with closing(sessions.open_db()) as db:
        learning.setup(db)
        assert not cr.eligible(db, "a")
        with db:
            learning.write(db, "config", dict(chapters=True, allow=["a"]))
            assert cr.eligible(db, "a") and not cr.eligible(db, "b")
            db.execute("insert into repo_heads values('a','r','v2',1,'demo','[]')")
            db.execute(
                "insert into events(scope,sid,kind,body) values('a','task','决策','手动决定')"
            )
            page = dict(
                id="reader:r:overview:k",
                title="页面",
                summary="旧说明",
                detail="旧版",
                entries=[dict(path="src", blob="a")],
                historical=True,
                stale=True,
            )
            ev.record_page(db, "a", "v1", page)
            pack = dict(repo="r", rev="v2", pages=[page])
            targets = {"0": (page, [dict(path="src", blob="b")])}
            for bad in (
                "[]",
                "invalid",
                '{"0":"不可靠"}',
                '{"0":"测试通过，所有设备的所有功能都经过了人工验证"}',
            ):
                assert cr.apply(db, "a", pack, targets, bad) == 0
            result = json.dumps(
                {
                    "0": "点击文件后可以在当前页面查看下载进度和剩余时间。",
                    "1": "不得添加未请求的内容",
                }
            )
            assert cr.apply(db, "a", pack, targets, result) == 1
            assert [x["commit"] for x in ev.history(db, "a", page["id"])] == ["v1", "v2"]
            assert db.execute("select body from events where kind='决策'").fetchone() == (
                "手动决定",
            )
            assert not page["stale"]
            db.execute("insert into sync_config values('local.distill.off.a','1')")
            assert not cr.eligible(db, "a")
            assert not wiki.reader_pages(db, "a")


def test_focus_extracts_only_positions():
    assert cr.locations("返回见 src/app.dart:112-114，未运行测试。") == [("app.dart", "112")]
    assert not cr.safe_line("Authorization: Bearer value")
