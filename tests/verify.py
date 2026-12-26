import os
import subprocess
import sys
import tempfile
from pathlib import Path

from workkit_app.application import sessions as wk
from workkit_app.infrastructure.hooks import merge

with tempfile.TemporaryDirectory(dir=Path.cwd()) as root:
    wk.HOME = Path(root)
    db = wk.open_db()

    def ask(p, s="A", w=root, tid=None):
        d = dict(cwd=w, session_id=s, prompt=p, hook_event_name="UserPromptSubmit", turn_id=tid)
        return wk.handle(db, d).get("hookSpecificOutput", {}).get("additionalContext", "")

    ask("你好", "B")
    ask("以后月报请补充风险WK42")
    assert "WK42" in ask("生成月报", "B", tid="1")
    assert not ask("生成月报", "B", tid="1")
    assert not ask("生成月报", "B", root + "/other")
    ask("全局记住：周报优先成果")
    assert "成果" in ask("生成周报", "B", root + "/other")
    ask("记住密码：不应保存")
    assert not ask("密码")
    for i in range(13):
        ask(("约束" if i < 10 else "待办") + "：" + f"item-{i:02}")
    for i in range(200):
        ask("普通对话" + str(i))
        if i in (70, 150):
            db.close()
            db = wk.open_db()
    db.close()
    code = (
        "import os;from workkit_app.application import sessions as wk;wk.handle(wk.open_db(),"
        + repr(
            dict(
                cwd=root, session_id="A", prompt="进度：crashOK", hook_event_name="UserPromptSubmit"
            )
        )
        + ");os._exit(7)"
    )
    assert (
        subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, WORKKIT_HOME=root),
        ).returncode
        == 7
    )
    db = wk.open_db()
    card = ask("恢复上次任务", "C")
    assert all(f"item-{i:02}" in card for i in range(13)) and "crashOK" in card
    print("session isolation/global/crash/reload: PASS", len(card.encode()))
    for lo, hi in [(0, 100), (100, 100000)]:
        with db:
            for i in range(lo, hi):
                wk.save(
                    db,
                    wk.digest(os.path.normcase(os.path.realpath(root))),
                    "bulk",
                    "pref",
                    "月报风险" + "长" * 180 + str(i),
                )
        sizes = [len(ask("你好 " + str(i)).encode()) for i in range(100)]
        print(hi, "simple P95 bytes", sorted(sizes)[94])
        assert max(sizes) <= 200
        for mode, cap in wk.LIMITS.items():
            os.environ["WORKKIT_MODE"] = mode
            size = len(ask("月报风险").encode())
            print(mode, size, cap)
            assert 0 < size <= cap
    db.close()
    cfg = {"hooks": {"Stop": [{"hooks": [{"command": "old"}]}]}}
    script = Path("test.py")
    merge(merge(cfg, script), script)
    assert len(cfg["hooks"]["Stop"]) == 2
    merge(cfg, script, True)
    assert len(cfg["hooks"]["Stop"]) == 1
    print("PASS")
