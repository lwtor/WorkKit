"""Conservative lexical references for committed JVM and Dart files."""

import posixpath
import re
from collections import defaultdict
from typing import Any

from workkit_app.domain.privacy import PRIVATE, SECRET

MASK = re.compile(
    r'''//[^\n]*|/\*.*?(?:\*/|\Z)|""".*?"""|\x27\x27\x27.*?\x27\x27\x27|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*' ''',
    re.S | re.X,
)
TYPE = re.compile(r"\b(?:class|interface|object|enum|record|mixin|extension)\s+(\w+)")
METHOD = re.compile(
    r"^(?:@\w+\s+)*(?:(?:public|private|protected|static|final|abstract|synchronized|native|default|external|override)\s+)*(?!return\b|throw\b|await\b|new\b|if\b|else\b)(?:[\w.]+(?:<[^;={}]+>)?[?\[\]]*\s+)(\w+)\s*(?:<[^;={}]+>)?\("
)
FUN = re.compile(r"\bfun\s+(?:<[^>]+>\s*)?(?:[\w<>?]+\.)?(\w+)\s*\(")
CALL = re.compile(r"(?<![\w.])(\w+(?:\.\w+){0,2})\s*(?:<\w+>)?\(")
IMPORT = re.compile(r"""^\s*import\s+['"]([^'"]+\.dart)['"](?:\s+as\s+(\w+))?""")
JVM = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)(?:\s+as\s+(\w+))?")
BLOCK = {
    "if",
    "for",
    "while",
    "when",
    "switch",
    "catch",
    "return",
    "super",
    "this",
    "assert",
    "try",
    "synchronized",
}


def safe(name: str) -> bool:
    return (
        0 < len(name) < 180
        and name.isprintable()
        and not SECRET.search(name)
        and not PRIVATE.search(name)
    )


def parse(path: str, text: str) -> dict[str, Any]:
    dart = path.endswith(".dart")
    lines = text.split("\n")
    code = MASK.sub(lambda m: " " + "\n" * m[0].count("\n"), text)
    package = ""
    symbols: dict[str, int] = {}
    imports: dict[str, str] = {}
    calls: list[tuple[str, int, str]] = []
    parens = 0
    awaiting = False
    duplicate = set()
    owner = caller = ""
    depth = owner_level = call_level = 0
    for n, raw in enumerate(code.split("\n"), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("package "):
            package = line[8:].strip(" ;")
            continue
        if line.startswith("import "):
            imp = IMPORT.match(lines[n - 1]) if dart else JVM.match(line)
            if imp and safe(imp[1]) and not (dart and re.search(r"\b(show|hide)\b", lines[n - 1])):
                alias = imp[2] or (str(n) if dart else imp[1].split(".")[-1])
                if safe(alias):
                    imports[alias] = imp[1]
            continue
        if not awaiting and depth < owner_level:
            owner = ""
        if not awaiting and depth < call_level:
            caller = ""
        cls = TYPE.search(line) if not awaiting else None
        method = FUN.search(line) if path.endswith(".kt") else METHOD.match(line)
        if awaiting or (caller and depth >= call_level):
            method = None
        if cls and safe(cls[1]) and cls[1] not in ("class", "interface", "object"):
            owner = cls[1]
            owner_level = depth + 1
            awaiting = True
            symbols[owner] = n
            caller = ""
        elif method and safe(method[1]) and method[1] not in BLOCK:
            caller = (owner + "." if owner else "") + method[1]
            call_level = depth + 1
            awaiting = True
            if caller in symbols:
                duplicate.add(caller)
            symbols[caller] = n
            line = line[method.end() - 1 :]
        if caller and len(calls) < 600:
            for match in CALL.finditer(line):
                target = match[1]
                if safe(target) and target not in BLOCK:
                    calls.append((caller, n, target))
        if awaiting:
            parens = max(0, parens + line.count("(") - line.count(")"))
            if not parens:
                awaiting = False
        depth = max(0, depth + line.count("{") - line.count("}"))
    for name in duplicate:
        symbols.pop(name, None)
    return dict(
        mobile=True,
        package=package if safe(package) else "",
        symbols=dict(list(symbols.items())[:300]),
        imports=dict(list(imports.items())[:150]),
        calls=calls[:600],
    )


def links(graph: dict[str, dict[str, Any]]) -> list[str]:
    names: dict[str, set[tuple[str, str]]] = defaultdict(set)
    packages: dict[str, set[str]] = defaultdict(set)
    for path, data in graph.items():
        if "dart_package" in data:
            packages[data["dart_package"]].add(posixpath.join(posixpath.dirname(path), "lib"))
        if data.get("package"):
            for symbol in data["symbols"]:
                names[data["package"] + "." + symbol].add((path, symbol))
    out: dict[str, None] = {}
    for path, data in graph.items():
        if not data.get("mobile"):
            continue
        dart = path.endswith(".dart")
        aliases: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for alias, target in data["imports"].items():
            if dart:
                if target.startswith("package:"):
                    package, _, tail = target[8:].partition("/")
                    if len(packages[package]) != 1:
                        continue
                    dep = posixpath.join(next(iter(packages[package])), tail)
                else:
                    dep = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
                if dep not in graph:
                    continue
                for symbol in graph[dep]["symbols"]:
                    if not symbol.startswith("_"):
                        aliases[("" if alias.isdigit() else alias + ".") + symbol].add(
                            (dep, symbol)
                        )
            else:
                candidates = names.get(target, set())
                if len(candidates) != 1:
                    continue
                dep, symbol = next(iter(candidates))
                aliases[alias].add((dep, symbol))
            if dep != path:
                out[f"导入 {path} → {dep}"] = None
        for caller, line, token in data["calls"]:
            owner = caller.rpartition(".")[0]
            local = owner + "." + token.removeprefix("this.")
            root, _, attr = token.partition(".")
            if local in data["symbols"]:
                found = {(path, local)}
            elif token in data["symbols"]:
                found = {(path, token)}
            elif token in aliases:
                found = aliases[token]
            elif attr and root in aliases:
                found = {(p, s + "." + attr) for p, s in aliases[root]}
            elif not dart:
                found = names.get(data["package"] + "." + token, set())
            else:
                continue
            if len(found) != 1:
                continue
            dep, symbol = next(iter(found))
            n = graph[dep]["symbols"].get(symbol)
            if n and (dep != path or symbol != caller) and safe(caller):
                out[f"静态调用 {path}:{line} · {caller} → {dep}:{n} · {symbol}"] = None
                if dep != path:
                    out[f"导入 {path} → {dep}"] = None
        if len(out) >= 5000:
            break
    return list(out)[:5000]
