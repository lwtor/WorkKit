import json

import pytest

from workkit_app.application.history import discover, review
from workkit_app.diagnostics import ValidationError


def test_local_history(db, workspace):
    p = workspace / "sessions/2026/12/27/demo.jsonl"
    p.parent.mkdir(parents=True)
    rows = [
        dict(type="session_meta", payload=dict(cwd=str(workspace / "project"))),
        dict(
            type="response_item",
            payload=dict(
                type="message",
                role="user",
                content=[dict(type="input_text", text="新建任务：整理需求")],
            ),
        ),
    ]
    rows.extend(
        dict(type="event_msg", payload=dict(type="user_message", message=t))
        for t in [
            "进度：已评审",
            "记住：使用中文回答",
            "不要保存这句话",
            "<environment_context>",
            "进度：已评审",
        ]
    )
    p.write_text("\n".join(map(json.dumps, rows)))
    [(meta, _, _)] = discover(workspace)
    assert "整理需求" not in str(meta)
    args = (db, workspace, meta["key"])
    items = review(*args)["items"]
    assert [r["kind"] for r in items] == ["任务", "进度", "偏好"]
    assert db.total_changes == 0
    selected = [r["token"] for r in items]
    with pytest.raises(ValidationError), db:
        review(*args, selected[1:])
    for expected in [3, 0]:
        with db:
            result = review(*args, selected)
            assert result["added"] == expected
            assert result["skipped"] == 3 - expected
            assert result["target"]["task"]
    assert review(*args)["existing"] == "整理需求"
    db.execute("update task_state set archived=1")
    db.commit()
    assert review(*args)["archived"]
    with pytest.raises(ValidationError), db:
        review(*args, selected)
    assert db.execute("select title from task_info").fetchall() == [("整理需求",)]
    assert db.execute("select count(*) from events").fetchone() == (2,)
    p.write_text(json.dumps(rows[0]))
    with pytest.raises(ValidationError):
        review(*args, selected)


def test_manual_classification(db, workspace):
    log = workspace / "sessions/2026/12/27/demo.jsonl"
    log.parent.mkdir(parents=True)
    rows = [
        dict(type="session_meta", payload=dict(cwd=str(workspace / "project"))),
        dict(type="event_msg", payload=dict(type="user_message", message="请使用中文答复")),
    ]
    log.write_text("\n".join(map(json.dumps, rows)))
    args = (db, workspace, discover(workspace)[0][0]["key"])
    item = review(*args)["items"][0]
    with db:
        review(*args, [item["choices"]["偏好"]])
    assert db.execute("select kind,body from events").fetchall() == [("pref", "请使用中文答复")]
    assert not db.execute("select * from tasks").fetchall()


def test_scan_skips_empty_and_unknown(db, workspace):
    from workkit_app.application.history import summaries

    folder = workspace / "sessions/2026/12/27"
    folder.mkdir(parents=True)
    header = json.dumps(dict(type="session_meta", payload=dict(cwd=str(workspace / "demo")))) + "\n"
    (folder / "empty.jsonl").write_text(header)
    (folder / "real.jsonl").write_text(
        header
        + json.dumps(
            dict(type="event_msg", payload=dict(type="user_message", message="帮我整理周报"))
        )
    )
    keys = [m["key"] for m, _, _ in discover(workspace)]
    result = summaries(workspace, [*keys, "unknown"])
    assert result["skipped"] == 1
    assert [r["headline"] for r in result["rows"]] == ["帮我整理周报"]
    assert db.total_changes == 0
    with pytest.raises(ValidationError):
        summaries(workspace, keys * 5)


def test_oversized_tool_output_and_invalid_directory(workspace):
    from workkit_app.application.history import candidates

    path = workspace / "sessions/2026/12/27/demo.jsonl"
    path.parent.mkdir(parents=True)
    header = json.dumps(dict(type="session_meta", payload=dict(cwd="/tmp/\x00bad")))
    prompt = json.dumps(
        dict(type="event_msg", payload=dict(type="user_message", message="新建任务：核对数据"))
    )
    path.write_text(header + "\n" + "x" * (2**21) + prompt + "\n" + prompt)
    assert discover(workspace) == []
    assert list(candidates(path)) == [("任务", "核对数据")]


def test_discovered_preference_scopes(db, workspace):
    from workkit_app.application import projects as names
    from workkit_app.application import records, sessions

    folder = workspace / "sessions/2026/12/27"
    folder.mkdir(parents=True)
    for n in range(2):
        (folder / f"{n}.jsonl").write_text(
            json.dumps(
                dict(type="session_meta", payload=dict(cwd=str(workspace / str(n) / "same")))
            )
        )
    rows, projects = names.workspace_index(db, workspace)
    assert len({p["name"] for p in projects}) == 2
    scope = rows[0]["scope"]
    payload = dict(op="memory", scope=scope, body="周报优先列出成果")
    with db:
        records.change_memory(db, payload, codex=workspace)
    assert sessions.preferences(db, scope, "周报")
    assert not sessions.preferences(db, rows[1]["scope"], "周报")
    with pytest.raises(ValidationError), db:
        records.change_memory(db, payload | dict(scope="unknown"), codex=workspace)
    db.execute("insert into projects values('alias',?)", (scope,))
    assert dict(scope=scope, name="alias") in names.workspace_index(db, workspace)[1]


def test_index_rechecks_headers_and_links(workspace, monkeypatch):
    from workkit_app.application import history

    folder = workspace / "sessions/2026/12/27"
    folder.mkdir(parents=True)
    header = (
        json.dumps(dict(type="session_meta", payload=dict(cwd=str(workspace / "sample")))) + "\n"
    )
    for n in range(12):
        (folder / f"{n}.jsonl").write_text(header)
    rows = discover(workspace)
    key, path, _ = rows[0]
    calls = []
    from workkit_app.infrastructure import transcripts

    original = transcripts.read_header

    def count(home, file):
        calls.append(file)
        return original(home, file)

    monkeypatch.setattr(transcripts, "read_header", count)
    assert history.summaries(workspace, [key["key"]]) == dict(rows=[], skipped=0)
    assert calls == [path]
    path.write_text(header.replace("sample", "changed"))
    assert next(transcripts.lookup(workspace, [key["key"]]))[0]["project"] == "changed"
    path.unlink()
    try:
        path.symlink_to(rows[1][1])
    except OSError:
        pytest.skip("Symbolic links unavailable on this device")
    assert history.summaries(workspace, [key["key"]])["skipped"] == 1
    assert not list(transcripts.lookup(workspace / "other", [key["key"]]))


def test_candidates_do_not_treat_every_prompt_as_a_task(workspace):
    from workkit_app.application.history import candidates

    log = workspace / "test.jsonl"
    messages = [
        "现在情况如何？",
        "帮我整理周报",
        "已经完成验收",
        "下一步先检查数据",
        "使用中文回答",
        "请翻译这个句子",
        "新建任务：核对日志\n进度：读取完成\n无标签说明",
        "进度：不应出现\n密码：忽略",
    ]
    log.write_text(
        "\n".join(
            json.dumps(dict(type="event_msg", payload=dict(type="user_message", message=text)))
            for text in messages
        )
    )
    assert list(candidates(log)) == [
        ("消息", messages[0]),
        ("任务", messages[1]),
        ("进度", messages[2]),
        ("下一步", messages[3]),
        ("偏好", messages[4]),
        ("消息", messages[5]),
        ("任务", "核对日志"),
        ("进度", "读取完成"),
    ]
