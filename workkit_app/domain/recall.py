"""Offline query normalization and deterministic relevance ranking."""

import re

STOP = {
    "以后",
    "记住",
    "今后",
    "一下",
    "帮我",
    "请记",
    "我们",
    "一个",
    "增加",
    "使用",
    "我的",
    "所有",
    "需要",
    "要求",
    "每次",
    "希望",
    "不要",
    "现在",
    "开始",
}
ALIASES = {
    "月度工作总结": "月报",
    "周工作总结": "周报",
    "周度工作总结": "周报",
    "日工作总结": "日报",
    "季度工作总结": "季报",
    "年度工作总结": "年报",
}


def normalize(text: str) -> str:
    for phrase, alias in ALIASES.items():
        text = text.replace(phrase, alias)
    return text.lower().strip()


def terms(text: str) -> set[str]:
    return set(re.findall(r"(?=([一-鿿]{2}))", text)) | set(
        word
        for word in re.findall(r"[a-z0-9_-]{2,}", text.lower())
        if len(word) > 2 or word.isalpha()
    )


def query_terms(text: str) -> list[str]:
    normalized = normalize(text)
    # Include long-form keys from legacy indexes, without generic 工作/总结 matches.
    keys = terms(normalized) - STOP
    for phrase, alias in ALIASES.items():
        if alias in normalized:
            keys.add(phrase[:2])
    return sorted(keys)[:48]


def ranking(query: str, body: str, project: bool, ref: int) -> tuple[int, int, int, int]:
    q = normalize(query)
    b = normalize(body)
    common = terms(q).intersection(terms(b)) - STOP
    return (len(common), int(bool(q) and q in b), int(project), ref)


def opposites(body: str) -> set[str]:
    """Only suggest review when a single explicit choice is reversed."""
    pairs = (
        ("左对齐", "右对齐"),
        ("升序", "降序"),
        ("按时间正序", "按时间倒序"),
        ("用中文", "用英文"),
        ("必须包含", "禁止包含"),
    )
    for a, b in pairs:
        if body.count(a) + body.count(b) == 1:
            return {body.replace(a, b) if a in body else body.replace(b, a)}
    return set()
