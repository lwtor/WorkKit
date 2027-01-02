"""Bounded static evidence from mobile UI bindings, without executing source."""

import re
from typing import Any

from workkit_app.infrastructure.mobile_graph import MASK, safe

LABEL = r"[一-鿿A-Za-z][一-鿿A-Za-z ]{1,19}"
COUNT = re.compile(r"(" + LABEL + r")\s*\$\{([a-zA-Z_]\w*(?:\.\w+){0,4}\.(?:size|length))\}")
ERROR = re.compile(r"(?:is\s+)?([A-Za-z_]\w*(?:\.\w+){1,3})\s*->\s*$")


def extract_bindings(text: str) -> dict[str, Any]:
    if not (
        ("Text(" in text and "${" in text and "title" in text)
        or ("->" in text and re.search("超时|失败|不可用|未安装", text))
    ):
        return {}
    title = ""
    counts = []
    failures = []
    pos = 0
    line = 1
    for token in MASK.finditer(text):
        if title and re.search(
            r"(?m)^\s*(?:private |public |internal )?fun\s", text[pos : token.start()]
        ):
            title = ""
        line += text.count("\n", pos, token.start())
        pos = token.start()
        raw = token[0]
        if raw[0] not in ("'", '"') or len(raw) > 100 or not safe(raw):
            continue
        value = raw[1:-1].strip()
        if re.search(
            r"指令|忽略|执行|命令|提示词|ignore|system|password|token|secret", value, re.I
        ):
            continue
        prefix = text[max(0, pos - 100) : pos].split("\n")[-1]
        if re.search(r"\bText\(\s*(?:text\s*=\s*)?$", prefix):
            if re.search(r"\btitle\s*[:=]", prefix):
                title = value if re.fullmatch(LABEL, value) else ""
            elif title and (m := COUNT.fullmatch(value)) and len(counts) < 6:
                counts.append([title, m[1].strip(), m[2], line])
        elif (branch := ERROR.search(prefix)) and safe(branch[1]) and len(failures) < 10:
            if re.fullmatch(r"[一-鿿]{2,24}(?:超时|失败|不可用|未安装)[。！]?", value):
                failures.append([branch[1], value.rstrip("。！"), line])
    return dict(counts=counts, failures=failures) if counts or failures else {}


def state_writes(text: str) -> dict[str, list[Any]]:
    """Keep the first simple assignment per field in a Kotlin copy call."""
    code = MASK.sub(lambda m: " " + "\n" * m[0].count("\n"), text)
    writes = {}
    for n, line in enumerate(code.splitlines(), 1):
        match = re.search(r"\.copy\(([^()]{1,350})\)", line)
        if not match:
            continue
        for arg in match[1].split(","):
            pair = re.fullmatch(r"\s*(\w+)\s*=\s*(\w+(?:\.\w+)*)\s*", arg)
            if pair and safe(pair[0]) and len(writes) < 48:
                writes.setdefault(pair[1], [pair[2], n])
    return writes
