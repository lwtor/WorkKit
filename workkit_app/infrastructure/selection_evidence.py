"""Static Kotlin capability filters. Keep locations and identifiers, not source text."""

import re
from typing import Any

from workkit_app.infrastructure.mobile_graph import MASK, safe

DELEGATE = re.compile(r"\bfun\s+(\w+)\(\)\s*:\s*List<\w+>\s*=\s*(\w+)\((\w+)\.([A-Z_]+)\)")
CALL = re.compile(r"runCatching\s*\{\s*\w+\.(\w+)\(\)\s*\}\s*\.onSuccess\b")
PREDICATE = re.compile(
    r"(\w+)\.takeIf\s*\{\s*it\.enabled\s*&&\s*\w+\([^{};]*?\)"
    r"\s*\.let\s*\{\s*(\w+)\s*->\s*\2 is \w+\.Success\s*&&\s*"
    r"\2\.value\.supports\((\w+)\)\s*\}\s*\}"
)


def extract_selection(text: str) -> dict[str, Any]:
    if ".supports(" not in text and "列表" not in text:
        return {}
    code = MASK.sub(lambda m: " " + "\n" * m[0].count("\n"), text)
    result: dict[str, Any] = {}
    for fn in list(DELEGATE.finditer(code))[:24]:
        name, helper, enum, option = fn.groups()
        signature = re.search(
            r"\bfun\s+" + helper + r"\((\w+):\s*" + enum + r"\)\s*:\s*List<\w+>\s*\{", code
        )
        if not signature or not safe(fn[0]):
            continue
        body = re.split(r"\bfun\s+", code[signature.end() : signature.end() + 4000], 1)[0]
        gate = PREDICATE.search(body)
        source = re.search(
            r"val (\w+) = runCatching\s*\{\s*(\w+\.installed)\(\)\s*\}\.getOrDefault\(emptyList\(\)\)",
            body,
        )
        if not source or not gate or gate[3] != signature[1] or not safe(source[2]):
            continue
        chain = re.search(
            r"val (\w+) = coroutineScope\s*\{\s*"
            + source[1]
            + r"\.map\s*\{\s*"
            + gate[1]
            + r"\s*->\s*async\s*\{\s*$",
            body[: gate.start()],
        )
        if not chain or not re.match(
            r"\s*\}\s*\}\.awaitAll\(\)\.filterNotNull\(\)\s*\}", body[gate.end() :]
        ):
            continue
        if not re.search(r"\breturn\s+" + chain[1] + r"\s*\}", body[gate.end() :]):
            continue
        result.setdefault("filters", []).append(
            [
                name,
                option,
                source[2],
                code.count("\n", 0, fn.start()) + 1,
                code.count("\n", 0, signature.end() + gate.start()) + 1,
            ]
        )
    if "列表" in text:
        # Never infer the UI subject from a commented-out failure branch.
        lines = MASK.sub(
            lambda m: m[0] if m[0].startswith('"无法读取') else " " + "\n" * m[0].count("\n"),
            text,
        ).splitlines()
        for call in list(CALL.finditer(code))[:30]:
            n = code.count("\n", 0, call.start()) + 1
            block = "\n".join(lines[n - 1 : n + 48])
            failure = re.search(
                r'\.onFailure\s*\{[^"]{0,500}message\s*=\s*"无法读取([一-鿿]{2,10})列表[。！]?"',
                block,
            )
            if not failure or not safe(call[1]) or not safe(failure[1]):
                continue
            if re.search(r"指令|忽略|执行|命令|提示词", failure[1]):
                continue
            if re.search(
                r"\bfun\s+|runCatching", block[block.find("runCatching") + 11 : failure.start()]
            ):
                continue
            result.setdefault("consumers", []).append([call[1], failure[1], n])
    return result
