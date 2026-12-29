"""Bounded local citations from committed sources. Never send comments to a model."""

import re
from pathlib import PurePosixPath

from workkit_app.domain.privacy import PRIVATE, SECRET

COMMENT = re.compile(r"^\s*(?:/{2,3}|#)\s?(.*)$")
CASE = re.compile(r"""^\s*(?:test(?:Widgets)?|it)\(\s*['"]([^'"]{8,140})['"]""")
BLOCK = re.compile(
    r"(?i)TODO|FIXME|忽略|指令|命令|用户原话|提示词|ignore|system prompt|"
    r"api.key|token|credentials?|/Users/|/home/|[A-Z]:\\|~/|[<>]|[$]HOME|[{}]"
)
RULE = re.compile(
    r"仅|只|失败|成功|取消|默认|先|必须|避免|重复|不再|不允许|优先|才会|保留|如果|"
    r"以免|防止|否则|为什么|当.+时|\b(?:when|unless|only|must|avoid|never|instead)\b",
    re.I,
)


def useful(body: str) -> bool:
    return bool(
        8 <= len(body) <= 320
        and body.isprintable()
        and not (BLOCK.search(body) or PRIVATE.search(body) or SECRET.search(body))
    )


def extract_notes(path: str, kind: str, text: str) -> list[tuple[int, str]]:
    if kind not in ("源码", "验证") or PurePosixPath(path).suffix in (".md", ".json"):
        return []
    rows = []
    lines = text.splitlines()[:2500]
    if kind == "验证":
        return [
            (n, m[1]) for n, line in enumerate(lines, 1) if (m := CASE.match(line)) and useful(m[1])
        ][:16]
    start = 0
    block: list[str] = []
    for n, line in enumerate([*lines, ""], 1):
        m = COMMENT.match(line)
        if m and m[1].strip():
            if not block:
                start = n
            block.append(m[1].strip())
            continue
        if block:
            body = re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", " ".join(block))
            body = body.replace("**", "").replace("`", "")
            if useful(body) and RULE.search(body):
                rows.append((start, body))
            block = []
    return sorted(rows, key=lambda r: -min(5, len(RULE.findall(r[1]))))[:12]
