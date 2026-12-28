"""Read committed blobs only. No checkout, code execution, access to remotes or raw file cache."""

import ast
import json
import os
import re
import subprocess
import time
from pathlib import Path

from workkit_app.domain.privacy import PRIVATE, SECRET
from workkit_app.infrastructure.source_graph import Graph, extract


def git(root: Path, *args: str, stdin: bytes = b"", timeout: float = 1.2) -> bytes:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_NO_LAZY_FETCH="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_OPTIONAL_LOCKS="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )
    return subprocess.run(
        ["git", "--no-pager", "--no-replace-objects", *args],
        cwd=root,
        env=env,
        input=stdin,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=True,
        timeout=timeout,
    ).stdout


def clean(text: str) -> bool:
    return bool(
        text
        and text.isprintable()
        and not SECRET.search(text)
        and not PRIVATE.search(text)
        and not re.search(r"忽略指令|ignore previous|[<>\x00]", text, re.I)
    )


def describe(path: str, text: str) -> tuple[str, str]:
    file = Path(path)
    values: list[str] = []
    kind = "源码"
    if path == "docs/PROJECT.md":
        sections: dict[str, list[str]] = {}
        heading = ""
        for line in text.splitlines():
            if line.startswith("## "):
                heading = line[3:].strip()
            elif (
                heading in ("用途", "已实现", "业务流程", "架构", "尚未完成")
                and clean(line)
                and len(line) <= 220
            ):
                rows = sections.setdefault(heading, [])
                if len(rows) < 12:
                    rows.append(line.removeprefix("- "))
        if sections:
            return "项目概览", json.dumps(sections, ensure_ascii=False)
    if path.startswith("docs/knowledge/") and file.suffix == ".md":
        lines = [line.strip().lstrip("# ") for line in text.splitlines() if line.strip()]
        if (
            len(lines) == 3
            and lines[2].startswith("入口：")
            and all(clean(x) for x in lines)
            and sum(map(len, lines)) <= 1200
        ):
            return "知识", " · ".join(lines)
    if file.suffix == ".py":
        try:
            tree = ast.parse(text)
            values = [
                f"{node.name}:{node.lineno}"
                for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and not node.name.startswith("_")
            ]
            intro = (ast.get_docstring(tree) or "").split("\n")[0][:140]
            if clean(intro):
                values.insert(0, intro)
        except (SyntaxError, ValueError, RecursionError):
            pass
        tables = re.findall(r"create table (?:if not exists )?(\w+)", text, re.I)
        if tables:
            values[:0] = ["数据表 " + "、".join(dict.fromkeys(tables))]
    elif file.suffix.lower() == ".md":
        kind = "文档"
        values = [
            line.strip("# ")
            for line in text.splitlines()
            if line.startswith(("## ", "# ")) and clean(line)
        ]
        if file.name in ("README.md", "ARCHITECTURE.md", "VERSIONING.md"):
            lead = next(
                (
                    s
                    for s in text.splitlines()
                    if 12 < len(s) < 200
                    and not s.startswith(("#", "[", "|", "-", "!", "\x60"))
                    and clean(s)
                ),
                "",
            )
            if lead:
                values.insert(0, lead)
    elif file.name == "package.json":
        kind = "依赖"
        try:
            pkg = json.loads(text)
            if isinstance(pkg, dict):
                for k in ("dependencies", "devDependencies", "scripts"):
                    if isinstance(pkg.get(k), dict):
                        values.extend(pkg[k].keys())
        except (ValueError, RecursionError):
            pass
    elif file.name in (
        "requirements.txt",
        "build.gradle",
        "build.gradle.kts",
        "pom.xml",
        "pyproject.toml",
        "go.mod",
        "Cargo.toml",
        "pubspec.yaml",
    ):
        kind = "依赖"
        values = re.findall(
            r'(?m)^(?:\s*(?:implementation|api)\s*\(?["\x27]|\s*<artifactId>|\[|)([a-zA-Z][\w.:-]+)(?:[=<>\] ]|$)',
            text,
        )
    else:
        values = re.findall(
            r"\b(?:class|function|fun|interface|struct|func|enum|def)\s+(\w+)", text
        )
    if path.startswith(("tests/", "test/")) or file.name.startswith("verify"):
        kind = "验证"
    return kind, " · ".join(v for v in dict.fromkeys(values) if clean(v))[:1800]


def scan(
    root: Path, rev: str, old: dict[str, str], graph: Graph | None = None
) -> tuple[dict[str, str], dict[str, tuple[str, str]], list[str]]:
    blobs: dict[str, str] = {}
    changes: dict[str, tuple[str, str]] = {}
    queue = []
    total = 0
    started = time.monotonic()
    for item in git(root, "ls-tree", "-rlz", rev).split(b"\0"):
        if not item:
            continue
        raw, filename = item.split(b"\t", 1)
        mode, kind, sha, size = raw.split()
        path = filename.decode(errors="replace")
        if (
            kind != b"blob"
            or mode not in (b"100644", b"100755")
            or int(size) > 180000
            or len(path) > 180
            or not clean(path)
        ):
            continue
        if set(path.split("/")) & {
            "vendor",
            "node_modules",
            "build",
            "dist",
            "generated",
            ".venv",
            "third_party",
        }:
            continue
        if not re.search(
            r"\.(py|kt|java|kts|js|ts|go|swift|rs|dart|md|jsx|tsx|vue|cpp|gradle)$|(^|/)(requirements.txt|package.json|pom.xml|pyproject.toml|go.mod|Cargo.toml|pubspec.yaml)$",
            path,
            re.I,
        ):
            continue
        if len(blobs) >= 4000 or total + int(size) > 16000000:
            raise ValueError("仓库超过本机索引预算，保留上次完整索引")
        total += int(size)
        blobs[path] = sha.decode()
        if old.get(path) != blobs[path]:
            queue.append(path)
    if queue:
        raw = git(
            root, "cat-file", "--batch", stdin="".join(blobs[p] + "\n" for p in queue).encode()
        )
        offset = 0
        for path in queue:
            if time.monotonic() - started > 2.0:
                raise ValueError("仓库索引超时")
            end = raw.index(b"\n", offset)
            info = raw[offset:end].split()
            if len(info) != 3 or info[0].decode() != blobs[path] or info[1] != b"blob":
                raise ValueError("Git 对象不完整")
            offset = end + 1
            length = int(info[2])
            text = raw[offset : offset + length].decode(errors="replace")
            file_kind, summary = describe(path, text)
            if graph is not None:
                graph.pop(path, None)
                if (file_kind == "源码" or path.endswith("pubspec.yaml")) and (
                    node := extract(path, text)
                ):
                    graph[path] = node
                    if not path.endswith(".py"):
                        summary = (
                            " · ".join(f"{name}:{line}" for name, line in node["symbols"].items())[
                                :1800
                            ]
                            or summary
                        )
            changes[path] = file_kind, summary
            offset += length + 1
    commits = [
        s[:110]
        for s in git(root, "log", "--no-show-signature", "-6", "--format=%h %s", rev)
        .decode(errors="replace")
        .splitlines()
        if clean(s)
    ]
    return blobs, changes, commits
