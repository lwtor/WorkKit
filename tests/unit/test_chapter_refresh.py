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


def test_cold_start_is_opt_in_and_scoped():
    from workkit_app.application import project_portrait as pp

    with closing(sessions.open_db()) as db:
        learning.setup(db)
        scope = "a" * 64
        cfg = dict(chapters=True, budget=30000, allow=[scope])
        learning.configure(db, cfg)
        assert not cr.cold_start(db, scope)
        learning.configure(db, dict(cfg, bootstrap=True))
        assert cr.eligible(db, scope) and cr.cold_start(db, scope)
        assert not cr.eligible(db, "b" * 64)
        with db:
            assert not cr.seed_request(db, scope, "sid", "1", [])
            db.execute("insert into sync_config values(?,?)", (pp.KEY + scope, '{"stamp":"prior"}'))
            assert not cr.cold_start(db, scope)


def test_no_model_for_unchanged_chapter(tmp_path):
    with closing(sessions.open_db()) as db:
        with db:
            db.execute(
                "insert into repo_files values('a','r','main.dart',?,'源码','可忽略的摘要')",
                ("a" * 40,),
            )
        page = dict(
            historical=True,
            stale=True,
            title="模块",
            summary="历史摘要",
            entries=[dict(path="main.dart", blob="a" * 40)],
        )
        prompt, targets = cr.packet(db, "a", tmp_path, dict(repo="r", pages=[page]))
        assert not targets and "可忽略的摘要" not in prompt


def test_stop_reservation_scales_with_evidence():
    assert cr.estimate(True) == 27000
    assert 13051 <= cr.estimate(False, "x" * 1850) <= 30000 - 15610
    assert cr.estimate(False, "文" * 1850) > 30000 - 15610
    assert cr.estimate(False, "x" * 40000) == 27000


def test_incremental_topics_respect_consent_and_same_commit(db):
    learning.setup(db)
    pack = dict(repo="r", rev="commit", pages=[])
    with db:
        for path in ("a.dart", "b.dart", "x/c.dart", "y/c.dart"):
            db.execute("insert into repo_files values('s','r',?,?,'源码','')", (path, "a" * 40))
    cr.discover(db, "s", pack, [("a.dart", "3")])
    assert not cr.pending_topics(db, "s", pack)
    with db:
        learning.write(db, "config", dict(bootstrap=True, chapters=True, allow=["s"]))
    cr.discover(db, "s", pack, [("a.dart", "3"), ("c.dart", "4")])
    assert list(cr.pending_topics(db, "s", pack)) == ["a.dart"]
    first = cr.attempt_id(db, "s", pack)
    cr.discover(db, "s", pack, [("a.dart", "3")])
    assert cr.attempt_id(db, "s", pack) == first
    cr.discover(db, "s", pack, [("b.dart", "7")])
    assert cr.attempt_id(db, "s", pack) != first
    assert not cr.pending_topics(db, "other", pack)
    pack["pages"].append(dict(group="已实现", entries=[dict(path="a.dart")]))
    assert list(cr.pending_topics(db, "s", pack)) == ["b.dart"]


def test_automatic_candidates_exclude_support_files_before_limit(db):
    from workkit_app.application import project_portrait, repo_knowledge

    files = {f"app/src/androidTest/p/Case{i}.kt": "b" for i in range(20)}
    files.update(
        {
            "build-logic/Build.kt": "b",
            "src/test/kotlin/Example.kt": "b",
            "src/main/kotlin/Reader.kt": "c",
        }
    )
    with db:
        repo_knowledge.record_delta(db, "p", "r", "old", "new", {}, files)
    delta = project_portrait.value(db, "local.delta.p.r")
    assert delta["topics"] == ["src/main/kotlin/Reader.kt"]
    assert delta["groups"][0]["count"] == 23
    assert repo_knowledge.implementation("src/main/kotlin/Latest.kt")


def test_source_intro_fast_path_keeps_evidence():
    from workkit_app.infrastructure.repository_scan import source_intro

    result = source_intro("private val other = 1\n// 默认只读取本地记录\n  title: '任务记录'")
    assert "L2" in result and "任务记录" in result


def test_changed_excerpt_keeps_new_positions_and_filters_private_lines():
    diff = """--- a/file
+++ b/file
@@ -1,2 +4,4 @@
-oldState()
+import example
+val password = "hidden"
+goHome()
+// comment
@@ -9 +22 @@
-old()
+openShelf()
"""
    assert cr.changed_excerpt(diff) == [(6, "+goHome()"), (22, "+openShelf()")]


def test_topic_diff_requires_matching_revision_and_literal_path(monkeypatch, tmp_path):
    rev = "b" * 40
    delta = dict(before="a" * 10, after=rev[:10], topics=["src/[ui].kt"])
    monkeypatch.setattr(cr.portrait, "value", lambda *_: delta)
    calls = []

    def diff(root, *args):
        calls.append(args)
        return b"@@ -0,0 +7 @@\n+openShelf()"

    monkeypatch.setattr(cr, "git", diff)
    pack = dict(repo="r", rev=rev)
    assert not cr.topic_changes(None, "s", tmp_path, pack, "src/other.kt")
    assert cr.topic_changes(None, "s", tmp_path, pack, "src/[ui].kt") == [(7, "+openShelf()")]
    pack["rev"] = "c" * 40
    assert not cr.topic_changes(None, "s", tmp_path, pack, "src/[ui].kt")
    assert len(calls) == 1 and calls[0][0] == "--literal-pathspecs"
