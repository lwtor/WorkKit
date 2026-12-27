import json

import pytest

from workkit_app.application.history import discover, review
from workkit_app.diagnostics import ValidationError


def test_local_history(db, workspace):
    p = workspace / "sessions/2026/12/27/demo.jsonl"
    p.parent.mkdir(parents=True)
    rows = [
        dict(type="session_meta", payload=dict(cwd="/tmp/project")),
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
    p.with_name("link.jsonl").symlink_to(p)
    [(meta, _, _)] = discover(workspace)
    assert "整理需求" not in str(meta)
    args = (db, workspace, meta["key"])
    items = review(*args)["items"]
    assert [r["kind"] for r in items] == ["任务", "进度", "偏好"]
    assert db.total_changes == 0
    selected = [r["token"] for r in items]
    with pytest.raises(ValidationError), db:
        review(*args, selected[1:])
    for _ in range(2):
        with db:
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
        dict(type="session_meta", payload=dict(cwd="/tmp/project")),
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
    header = json.dumps(dict(type="session_meta", payload=dict(cwd="/tmp/demo"))) + "\n"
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
