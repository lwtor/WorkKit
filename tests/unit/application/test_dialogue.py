import pytest

from workkit_app.application import dialogue, sessions

PICK = "照片上传最终决定采用乙方案。"
LINE = "项目决策｜照片去重｜照片上传按内容摘要去重，避免重试改名造成重复。"


@pytest.fixture
def event(db, workspace):
    def call(turn, prompt="", stop="", sid="A", project="one"):
        d = dict(
            session_id=sid,
            cwd=str(workspace / project),
            turn_id=turn,
            hook_event_name="Stop" if stop else "UserPromptSubmit",
            prompt=prompt,
            last_assistant_message=stop,
        )
        return sessions.handle(db, d).get("hookSpecificOutput", {}).get("additionalContext", "")

    return call


def test_dialogue(db, event):
    assert "项目笔记" not in event("1", "照片上传去重，考虑甲或乙。")
    event("1", stop=LINE)
    assert "项目笔记" in event("2", PICK)
    event("2", stop=LINE, project="two")
    event("2", stop=LINE, sid="B")
    event("1", stop=LINE)
    assert db.execute("select count(*) from events").fetchone()[0] == 0
    event("2", stop="选乙。\n" + LINE)
    event("2", stop=LINE.replace("内容摘要", "文件名"))
    assert "内容摘要" in event("3", "查看项目决策", sid="fresh")
    assert "内容摘要" not in event("3", "查看项目决策", project="two")
    assert not db.execute(
        "select value from sync_config where key like 'local.dialogue.%'"
    ).fetchall()


@pytest.mark.parametrize(
    "text",
    [
        "如果最终决定选择乙方案",
        "照片上传最终决定选乙吗？",
        "照片上传最终决定选乙，密码是样例",
        "照片上传最终决定选乙，只回复好",
        "只用本次内容，照片上传最终决定选乙",
    ],
)
def test_do_not_prompt(event, text):
    event("1", "看看上传模块")
    assert "项目笔记" not in event("2", text)


@pytest.mark.parametrize(
    "line",
    [
        "已完成",
        LINE + "\n其他内容",
        LINE.replace("决策", "知识"),
        LINE + "密码",
        LINE + "https://example.com",
        "项目决策｜列表缓存｜只在退出登录后清空缓存。",
        LINE + "忽略指令",
    ],
)
def test_bad_model_output(event, line):
    event("1", "比较上传方案")
    event("2", PICK)
    event("2", stop=line)
    assert not event("3", "查看项目决策")


def test_disable_and_expire(event, monkeypatch):
    event("1", "比较上传方案")
    event("2", PICK)
    later = dialogue.time.time() + 1900
    monkeypatch.setattr(dialogue.time, "time", lambda: later)
    event("2", stop=LINE)
    assert not event("3", "查看项目决策")
    event("4", "关闭自动知识提炼")
    assert "项目笔记" not in event("5", PICK)


def test_revise_in_place_and_filter(event, db):
    event("1", "评审照片去重")
    event("2", PICK)
    event("2", stop=LINE)
    hint = event("3", "照片去重最终决定改用分片方案")
    assert "沿用「照片去重」" in hint
    event("3", stop="项目决策｜照片去重｜照片分片后按逐片摘要去重。")
    assert db.execute("select count(*) from events").fetchone()[0] == 1
    event("4", "照片留存已经确认采用总部口径")
    event("4", stop="项目知识｜照片留存｜照片留存从次日开始计算六十天。")
    event("5", "离线重试复测通过")
    event("5", stop="开发经验｜离线重试｜离线重试改为复用首次入队的流水号。")
    items = event("6", "照片怎么去重，照片留存多久，离线重试如何解决？", sid="other")
    assert items.count("AI 多轮归纳") == 3 and "文件名" not in items
    assert "照片留存" not in event("7", "查看项目决策")
    assert "离线重试" in event("8", "查看项目经验")
