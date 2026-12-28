"""Local, incremental Codex transcript filtering."""

import json
import re
import tempfile
from pathlib import Path

from workkit_app.domain.identity import digest
from workkit_app.domain.privacy import PRIVATE, SECRET

SIGNAL = re.compile(
    "希望|以后|必须|不允许|不要|选择|统一|优先|习惯|决定|确认|规则|完成|错误|需求|方案|开发|项目|修复|采用|实现|优化|总结|支持|保留|默认|always|prefer|require",
    re.I,
)
SKIP = re.compile(
    r"^(继续|好的?|可以|谢谢|是的|同意|再试一次|打开管理页面|查看进度|ok|yes)[。！!，, \\s]*$", re.I
)


def clean(s):
    if not isinstance(s, str):
        return ""
    s = re.sub(
        r"https?://\S+|(?:[A-Za-z]:[\\/]|/(?:Users|home|mnt)/)\S+|[\w.+-]+@[\w.-]+|[0-9a-fA-F]{16,}|\b\d{7,}\b",
        " ",
        s,
    )
    s = " ".join(s.split())
    if (
        not s
        or SECRET.search(s)
        or PRIVATE.search(s)
        or any(c in s for c in "<>{}")
        or re.search("不要记录|不要保存|不需要记录|不要提炼|不要学习|只用本次提供", s)
    ):
        return ""
    return s[:180]


def recalled(sid):
    if not isinstance(sid, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,100}", sid):
        return ""
    f = Path(tempfile.gettempdir()) / "hindsight-codex" / (sid + ".json")
    try:
        if f.is_symlink() or f.stat().st_size > 256000:
            return ""
        j = json.loads(f.read_bytes())
        if j.get("turns") and j.get("turns") == j.get("injectedAtTurn"):
            return clean(j.get("reflectAnswer"))
    except (ValueError, OSError, AttributeError):
        pass
    return ""


def collect(file: Path, start=0):
    selected = {}
    turns = 0
    hindsight = 0
    with file.open("rb") as stream:
        stream.seek(start)
        while True:
            offset = stream.tell()
            raw = stream.readline(1048577)
            if not raw or not raw.endswith(b"\n"):
                if len(raw) > 1048576:
                    while raw and not raw.endswith(b"\n"):
                        raw = stream.readline(1048576)
                    if raw:
                        continue
                break
            if b'"session_end"' in raw or b'"thread_closed"' in raw:
                try:
                    if json.loads(raw)["payload"]["type"] in ("session_end", "thread_closed"):
                        turns += 15
                except (ValueError, TypeError, KeyError):
                    pass
            if b'"response_item"' not in raw and b'"event_msg"' not in raw:
                continue
            try:
                r = json.loads(raw)
                p = r["payload"]
                snippets = []
                if r["type"] == "response_item" and p.get("role") in ("user", "developer"):
                    for c in p.get("content", []):
                        text = c.get("text", "").strip()
                        if p["role"] == "developer":
                            if text.startswith("<hindsight_memory>"):
                                hindsight += 1
                                snippets.append(
                                    ("历史参考", text.split(">", 1)[1].split("</", 1)[0])
                                )
                            continue
                        if "# My request:" in text:
                            text = text.split("# My request:")[-1].strip()
                        if text.startswith(("<", "# AGENTS.md")):
                            continue
                        snippets.append(("用户", text))
                elif r["type"] == "event_msg" and p.get("type") == "user_message":
                    snippets.append(("用户", p["message"]))
                elif r["type"] == "event_msg" and p.get("type") == "task_complete":
                    turns += 1
                    text = p.get("last_agent_message") or ""
                    snippets += [
                        ("已提炼", line)
                        for line in text.splitlines()
                        if line.startswith(("项目知识｜", "项目决策｜", "开发经验｜"))
                    ]
                for kind, text in snippets:
                    if text.startswith("<") or re.search(
                        "不要保存|不要提炼|不要记录|只用本次提供", text
                    ):
                        continue
                    for line in text.splitlines()[:18]:
                        body = clean(line)
                        if (
                            len(body) < 7
                            or SKIP.fullmatch(body)
                            or body.startswith(("#", "|", "```", "PS ", "+ ", "-  "))
                        ):
                            continue
                        score = len(set(SIGNAL.findall(body))) + int(kind == "用户")
                        if not score and kind != "已提炼":
                            continue
                        token = digest(body)[:12]
                        selected.setdefault(token, (score, kind, body[:115]))
            except (AttributeError, TypeError, ValueError, KeyError, RecursionError):
                continue
    ranked = sorted(reversed(list(selected.items())), key=lambda x: x[1][0], reverse=True)
    return offset, turns, hindsight, [[k, v[1], v[2]] for k, v in ranked[:18]]
