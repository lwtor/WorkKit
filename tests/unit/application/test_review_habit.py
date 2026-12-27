import subprocess
import uuid

import pytest

from workkit_app.application import review_habit as habit
from workkit_app.application import sessions
from workkit_app.infrastructure.repository_identity import fingerprint, repository_key


def test_origin(workspace):
    url = "https://user:secret@github.com/Owner/Repo.git?token=test"
    assert (
        fingerprint(url)
        == fingerprint("git@github.com:owner/repo.git")
        == fingerprint("ssh://git@github.com/owner/repo")
    )
    assert fingerprint(url) != fingerprint("git@gitlab.com:owner/repo.git")
    assert not fingerprint("/tmp/a/b")
    subprocess.run(["git", "init", "-q"], cwd=workspace, check=True)
    subprocess.run(["git", "remote", "add", "origin", url], cwd=workspace, check=True)
    sub = workspace / "docs"
    sub.mkdir()
    assert repository_key(sub) == fingerprint(url)


@pytest.fixture
def send(db, monkeypatch):
    monkeypatch.setattr(habit, "repository_key", lambda cwd: cwd.split("-")[0])

    def submit(repo, prompt):
        response = sessions.handle(
            db,
            dict(
                cwd=repo,
                session_id="session",
                turn_id=uuid.uuid4().hex,
                hook_event_name="UserPromptSubmit",
                prompt=prompt,
            ),
        )
        return response.get("hookSpecificOutput", {}).get("additionalContext", "")

    return submit


RULE = "以后先出方案，确认后再实施"
REQ = "帮我重构整个登录模块"


def test_conversation(db, send):
    send("a", RULE)
    send("a-copy", RULE)
    assert not send("c", REQ)
    send("b", RULE)
    for prompt in (
        "帮我直接实现登录",
        "重构登录，不用等我确认",
        "实现登录，例如先出方案",
        "翻译这个需求",
        "你好",
    ):
        assert habit.HINT not in send("c", prompt)
    assert habit.HINT in send("c", REQ)
    assert not send("c-copy", REQ)
    send("c", "好")
    send("c", "这次先出方案，确认后再实施")
    assert habit.HINT in send("d", REQ)
    send("c", "这个项目以后先出方案，确认后再实施")
    assert habit.DEFAULT in send("e", REQ)
    assert habit.DEFAULT not in send("e", "帮我直接重构登录")
    assert habit.DEFAULT not in send("a", REQ)
    assert not db.execute("select 1 from events where scope='global'").fetchone()
    db.execute("insert into muted_prefs select max(id) from events")
    assert habit.HINT in send("f", REQ)
    send("f", "别再问我是否先出方案")
    assert not send("g", REQ)
    send("g", "开启跨项目方案建议")
    assert habit.HINT in send("g", REQ)


def test_exception_prevents_default(send):
    for repo in ("a", "b", "c"):
        send(repo, RULE)
    send("d", "这个项目不用等我确认")
    assert not send("d-copy", REQ)
    assert habit.DEFAULT not in send("d", REQ)
    assert habit.HINT in send("e", REQ)
    assert not send("e", REQ)
    assert not send("f", "帮我新增按钮文字")


def test_no_git_no_inference(send, monkeypatch):
    monkeypatch.setattr(habit, "repository_key", lambda cwd: None)
    for repo in ("a", "b", "c"):
        send(repo, RULE)
    assert not send("d", REQ)


@pytest.mark.parametrize(
    "answer,default",
    [("好", False), ("这次先出方案", False), ("这个项目以后都这样", True), ("不用，直接做", False)],
)
def test_actual_question(db, send, answer, default):
    for name in ("a", "b"):
        send(name, RULE)
    assert habit.HINT in send("c", REQ)
    sessions.handle(
        db,
        dict(
            cwd="c",
            session_id="session",
            hook_event_name="Stop",
            last_assistant_message="这次需要先出方案，等你确认后再实施吗？",
        ),
    )
    send("c", answer)
    assert (habit.DEFAULT in send("d", REQ)) is default


def test_no_question_no_learning(db, send):
    for name in ("a", "b"):
        send(name, RULE)
    send("c", REQ)
    sessions.handle(
        db,
        dict(
            cwd="c", session_id="session", hook_event_name="Stop", last_assistant_message="已完成。"
        ),
    )
    send("c", "这个项目以后都这样")
    assert habit.HINT in send("d", REQ)


def test_ambiguous_or_expired(db, send, monkeypatch):
    send("c", "以后都这样")
    assert not db.execute("select 1 from events").fetchone()
    for name in ("a", "b"):
        send(name, RULE)
    send("c", REQ)
    sessions.handle(
        db,
        dict(
            cwd="c",
            session_id="session",
            hook_event_name="Stop",
            last_assistant_message="这次需要先出方案，等你确认后再实施吗？",
        ),
    )
    later = habit.time.time() + 1801
    monkeypatch.setattr(habit.time, "time", lambda: later)
    send("c", "以后都这样")
    assert habit.HINT in send("d", REQ)
