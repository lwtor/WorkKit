"""Static source references, never imports or executes the indexed program."""

import ast
import posixpath
import re
from pathlib import PurePosixPath
from typing import Any

from workkit_app.domain.privacy import PRIVATE, SECRET
from workkit_app.infrastructure import mobile_graph

Graph = dict[str, dict[str, Any]]


def extract(path: str, text: str) -> dict[str, Any]:
    if path.endswith((".java", ".kt", ".dart")):
        return mobile_graph.parse(path, text)
    if path.endswith("pubspec.yaml"):
        match = re.search(r"(?m)^name:\s*([a-zA-Z_]\w*)", text)
        if match and mobile_graph.safe(match[1]):
            return dict(dart_package=match[1], symbols={}, imports={}, calls=[])
    tables: dict[str, set[str]] = {}
    symbols: dict[str, int] = {}
    imports: dict[str, str] = {}
    calls: list[tuple[str, int, str]] = []
    if path.endswith(".py"):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            return {}
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                base = (node.module or "").replace(".", "/")
                if node.level:
                    base = posixpath.normpath(
                        posixpath.join(posixpath.dirname(path), "../" * (node.level - 1), base)
                    )
                for alias in node.names:
                    imports[alias.asname or alias.name] = base + "/" + alias.name
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imports[alias.asname or alias.name.split(".")[0]] = (
                        alias.name if alias.asname else alias.name.split(".")[0]
                    ).replace(".", "/")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbols[node.name] = node.lineno
                for op in ast.walk(node):
                    if (
                        isinstance(op, ast.Constant)
                        and isinstance(op.value, str)
                        and re.match(
                            r"\s*(?:select|insert|update|delete|replace)\b", op.value, re.I
                        )
                    ):
                        names = re.findall(
                            r"\b(?:from|join|into|update)\s+([a-z_]\w*)", op.value, re.I
                        )
                        if names:
                            tables.setdefault(node.name, set()).update(names)
                    if not isinstance(op, ast.Call):
                        continue
                    fn = op.func
                    if isinstance(fn, ast.Name):
                        calls.append((node.name, op.lineno, fn.id))
                    elif isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                        calls.append((node.name, op.lineno, fn.value.id + "." + fn.attr))
    elif PurePosixPath(path).suffix in (".js", ".ts", ".jsx", ".tsx"):
        caller = ""
        for n, line in enumerate(text.splitlines(), 1):
            m = re.match(r"""\s*import\s+(.+?)\s+from\s+['"](\.[\w./-]+)['"]""", line)
            if m:
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), m[2]))
                for field in m[1].strip("{} ").split(","):
                    parts = field.strip().split(" as ")
                    imports[parts[-1]] = target + ("/" + parts[0] if "{" in m[1] else "")
            d = re.match(
                r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function|class|interface|type|const|let)\s+(\w+)",
                line,
            )
            if d:
                caller = d[1]
                symbols[caller] = n
            elif line.startswith("}"):
                caller = ""
            if caller and not line.strip().startswith(("//", "*")):
                for token in re.findall(r"(?<![.\w])(\w+(?:\.\w+)?)\s*\(", line):
                    if token != caller:
                        calls.append((caller, n, token))
    if not symbols and not imports:
        return {}

    def safe(x: str) -> bool:
        return len(x) < 180 and not SECRET.search(x) and not PRIVATE.search(x)

    return dict(
        tables={k: sorted(n for n in v if safe(n))[:10] for k, v in tables.items() if safe(k)},
        symbols={k: v for k, v in list(symbols.items())[:180] if safe(k)},
        imports={k: v for k, v in list(imports.items())[:120] if safe(k + v)},
        calls=[c for c in calls[:600] if safe(c[0] + c[2])],
    )


def edges(graph: Graph) -> list[str]:
    modules = {}
    for path in graph:
        base = path.rsplit(".", 1)[0]
        modules[base] = path
        modules[path] = path
        if base.endswith(("/__init__", "/index")):
            modules[posixpath.dirname(base)] = path
    result: dict[str, None] = dict.fromkeys(mobile_graph.links(graph))
    for path, data in graph.items():
        if data.get("mobile"):
            continue
        aliases = data["imports"]
        for target in aliases.values():
            dep = modules.get(target) or modules.get(posixpath.dirname(target))
            if dep and dep != path:
                result[f"导入 {path} → {dep}"] = None
        for caller, line, name in data["calls"]:
            root, _, attr = name.partition(".")
            target = aliases.get(root)
            if attr and not target:
                continue
            if target:
                dep = modules.get(target if attr else posixpath.dirname(target))
                symbol = attr or posixpath.basename(target)
            else:
                dep, symbol = path, root
            if not dep or symbol not in graph[dep]["symbols"]:
                continue
            n = graph[dep]["symbols"][symbol]
            result[f"静态调用 {path}:{line} · {caller} → {dep}:{n} · {symbol}"] = None
        if len(result) >= 5000:
            break
    return list(result)[:5000]
