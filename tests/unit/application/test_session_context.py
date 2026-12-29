import json
import os
import time

import pytest

from workkit_app.application import sessions


def test_peer_ignores_untrusted_rows_before_compaction_and_stale_cache(workspace, monkeypatch):
    monkeypatch.setattr(sessions.tempfile, "gettempdir", lambda: str(workspace))
    folder = workspace / "codex" / "sessions"
    folder.mkdir(parents=True)
    file = folder / "sample-id.jsonl"

    def row(role, body):
        return json.dumps(
            {"payload": {"role": role, "content": [{"text": "<hindsight_memory>" + body}]}}
        )

    file.write_text(
        "\n".join(
            [
                row("developer", "old"),
                '{"type":"compacted"}',
                "bad json",
                row("user", "user input"),
                row("developer", "kept"),
            ]
        )
    )
    event = {"transcript_path": str(file), "session_id": "sample-id"}
    cache = workspace / "hindsight-codex" / "sample-id.json"
    cache.parent.mkdir()
    cache.write_text(json.dumps({"turns": 2, "injectedAtTurn": 2, "reflectAnswer": "fresh"}))
    assert sessions.peer(event) == ["<hindsight_memory>kept", "fresh"]
    stamp = cache.stat().st_mtime
    with monkeypatch.context() as m:
        m.setattr(time, "time", lambda: stamp - 0.1)
        assert sessions.peer(event)[-1] == "fresh"
        m.setattr(time, "time", lambda: stamp - 5)
        assert "fresh" not in sessions.peer(event)
    old = time.time() - 60
    os.utime(cache, (old, old))
    assert sessions.peer(event) == ["<hindsight_memory>kept"]
    assert not sessions.peer({**event, "session_id": "../bad"})


@pytest.mark.parametrize("prompt", ["共享交接 演示：请核实结果", "共享偏好", "普通对话内容"])
def test_unpaired_workspace_never_queues(db, workspace, prompt):
    event = dict(
        hook_event_name="UserPromptSubmit", prompt=prompt, session_id="demo", cwd=str(workspace)
    )
    sessions.handle(db, event)
    sessions.handle(db, {**event, "hook_event_name": "Stop"})
    assert db.execute("select count(*) from sync_events").fetchone() == (0,)


def test_repeated_share_is_idempotent(db):
    with db:
        a = sessions.enqueue(db, "demo", "共享偏好", "使用中文")
        b = sessions.enqueue(db, "demo", "共享偏好", "使用中文")
    assert a == b and len(sessions.heads(db, "demo")) == 1
