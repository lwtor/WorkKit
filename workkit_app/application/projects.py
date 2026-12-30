"""Map known workspaces to UI labels without changing project bindings."""

import json
import os
import re
import tomllib
from collections import Counter
from functools import lru_cache
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from workkit_app.application import sessions as wk
from workkit_app.diagnostics import ValidationError
from workkit_app.infrastructure.attribution import evidence, normalized, thread_id
from workkit_app.infrastructure.codex_projects import registered
from workkit_app.infrastructure.repository_identity import repository_key, root_for
from workkit_app.infrastructure.transcripts import discover

PREFIX = "local.project.label."


@lru_cache(maxsize=256)
def cached_origin(folder: str, version: int) -> str | None:
    return repository_key(folder)


def origin(folder: Path) -> str | None:
    try:
        return cached_origin(str(folder), (folder / ".git/config").stat().st_mtime_ns)
    except OSError:
        return repository_key(str(folder)) if (folder / ".git").is_file() else None


def document(folder: Path, name: str) -> str:
    file = folder / name
    try:
        if file.is_symlink() or not file.is_file() or file.stat().st_size > 512000:
            return ""
        with file.open("rb") as f:
            return f.read(16384).decode("utf-8-sig", errors="ignore")
    except OSError:
        return ""


def safe_intro(text: str) -> bool:
    return bool(
        text
        and text.isprintable()
        and not wk.PRIVATE.search(text)
        and not wk.SECRET.search(text)
        and not re.search(r"[<>]|[A-Za-z]:[\\/]|/(?:home|Users)/", text)
    )


def profile(folder: Path) -> tuple[str, str]:
    for file in ("README.md", "README.zh-CN.md", "README", "PROJECT_CHARTER.md"):
        doc = document(folder, file)
        if not doc:
            continue
        for line in doc.splitlines()[:18]:
            line = line.strip()
            if line.startswith(("~~~", "```", "## ")):
                break
            if (
                len(line) < 10
                or not line[0].isalnum()
                or line.startswith(("npm ", "python ", "git ", "curl ", "pip "))
            ):
                continue
            if safe_intro(line):
                return line[:180] + ("…" if len(line) > 180 else ""), file
    for file in ("package.json", "pyproject.toml", "Cargo.toml"):
        raw = document(folder, file)
        if not raw:
            continue
        try:
            if file == "package.json":
                text = json.loads(raw).get("description")
            else:
                section = "project" if file == "pyproject.toml" else "package"
                text = tomllib.loads(raw).get(section, {}).get("description")
            if isinstance(text, str) and safe_intro(text):
                return text[:180], file
        except (ValueError, AttributeError, RecursionError):
            pass
    for config in ("settings.gradle", "settings.gradle.kts"):
        gradle = document(folder, config)
        modules = set(re.findall(r"(?::|/)module_([a-z0-9_]+)", gradle))
        labels = [
            label
            for mod, label in (
                ("assistant", "智能助手"),
                ("agent_host", "Agent 宿主"),
                ("circle2search", "圈选搜索"),
                ("home", "首页"),
                ("settings", "设置"),
            )
            if mod in modules
        ]
        if len(labels) >= 2:
            return "Gradle 多模块应用，包含" + "、".join(labels[:4]) + "等模块。", config
    for marker, label in (
        ("settings.gradle.kts", "Gradle 多模块工程"),
        ("settings.gradle", "Gradle 工程"),
        ("pubspec.yaml", "Dart 工程"),
        ("package.json", "JavaScript 工程"),
        ("pyproject.toml", "Python 工程"),
    ):
        if (folder / marker).is_file():
            return label + "，用途待补充", marker
    return "", ""


def decorate(
    db: Connection,
    projects: list[dict[str, str]],
    roots: dict[str, str],
    candidates: dict[str, Path],
    active: set[str],
) -> None:
    prefs = dict(db.execute("select key,value from sync_config where key glob 'local.card.*'"))
    by_scope = {p["scope"]: p for p in projects}
    active.update(s for (s,) in db.execute("select distinct scope from tasks"))
    for path, scope in roots.items():
        item = by_scope.get(scope)
        if not item:
            continue
        folder = candidates[path]
        text, source = profile(folder)
        manual = prefs.get("local.card.summary." + scope)
        item["summary"] = manual or text
        item["source"] = "手动填写" if manual else source
        item["folder"] = folder.name
        item["kind"] = "project" if scope in active else "candidate"
        item["why"] = (
            "已关联会话或登记"
            if scope in active
            else "仅检测到 Git 仓库"
            if not source and (folder / ".git").exists()
            else "项目文档或配置"
            if source
            else "仅工作空间目录"
        )
        if folder.name.lower().endswith("-release"):
            base = (
                roots.get(normalized(str(folder.with_name(folder.name[:-8]))))
                if len(folder.name) > 8
                else None
            )
            readme = document(folder, "README.md")
            if (
                base
                and base in by_scope
                and base != scope
                and folder.name[:-8].lower() in readme.lower()
                and re.search("分发|安装|installer|distribution", readme, re.I)
                and any((folder / n).is_file() for n in ("install.ps1", "install.sh"))
            ):
                item.update(kind="release", why="独立安装脚本与分发说明", owner=base)
                by_scope[base]["release"] = folder.name
        mode = prefs.get("local.card.mode." + scope)
        if mode in ("project", "hidden"):
            item.update(kind=mode, why="手动设置")


def update_card(db: Connection, home: Path, request: dict[str, Any]) -> dict[str, bool]:
    scope = request.get("scope")
    field = request.get("field")
    value = request.get("value")
    if (
        not isinstance(scope, str)
        or not isinstance(value, str)
        or field not in ("mode", "summary")
        or not known_scope(db, home, scope)
    ):
        raise ValidationError("项目或字段无效")
    value = value.strip()
    if field == "mode" and value not in ("project", "hidden", ""):
        raise ValidationError("显示方式无效")
    if field == "summary" and value and (len(value) > 180 or not safe_intro(value)):
        raise ValidationError("请填写不超过 180 字的单行简介，避免敏感内容、网址和路径")
    key = "local.card." + field + "." + scope
    with db:
        if value:
            db.execute("insert or replace into sync_config values(?,?)", (key, value))
        else:
            db.execute("delete from sync_config where key=?", (key,))
    return {"ok": True}


def workspace_index(
    db: Connection, home: Path, bindings: dict[str, str] | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Resolve directories once per snapshot. Explicit aliases take precedence."""
    hidden = {
        k.split(".", 2)[-1]
        for (k,) in db.execute(
            "select key from sync_config where key glob 'local.exclude.*' or key glob 'local.archived.*'"
        )
    }
    catalog = registered(home)
    rows = discover(home)
    explicit = {
        scope: name for name, scope in db.execute("select alias,scope from projects order by alias")
    }
    aliases: dict[str, str] = {}
    spaces: dict[str, list[str]] = {}
    candidates: dict[str, Path] = {}
    containers = set()
    primary: dict[str, str] = {}
    for n, d in catalog or []:
        primary.setdefault(n, normalized(d))
    for name, path in catalog or []:
        folder = Path(path)
        candidates[normalized(path)] = folder
        if folder.is_dir() and not root_for(path) and folder.parent != folder:
            try:
                for child in folder.iterdir():
                    if (
                        child.name.startswith(".")
                        or child.is_symlink()
                        or getattr(child, "is_junction", lambda: False)()
                    ):
                        continue
                    if (child / ".git").exists():
                        candidates[normalized(str(child))] = child
                        containers.add(normalized(path))
            except OSError:
                continue
    for cwd in sorted({c for _, _, c in rows}):
        root = root_for(cwd)
        if root and (catalog is not None or origin(root)):
            candidates[normalized(str(root))] = root
    roots: dict[str, str] = {}
    repos: dict[str, str] = {}
    for path, folder in sorted(
        candidates.items(), key=lambda pair: pair[0] not in primary.values()
    ):
        scope = wk.project_scope(db, folder)
        if (
            scope in hidden
            or wk.directory_id(folder) in hidden
            or (path in containers and scope not in explicit)
        ):
            continue
        options = [n for n, d in catalog or [] if normalized(d) == path and primary[n] == path]
        aliases.setdefault(scope, explicit.get(scope, options[0] if options else folder.name))
        roots[path] = scope
        groups = spaces.setdefault(scope, [])
        for n, d in catalog or []:
            if (
                path == normalized(d) or path.startswith(normalized(d) + os.sep)
            ) and n not in groups:
                groups.append(n)
        if (folder / ".git").exists():
            repo = origin(folder)
            if repo:
                repos[scope] = repo
    aliases.update(explicit)
    sessions: list[dict[str, Any]] = []
    origins: dict[str, set[str]] = {}
    by_thread: dict[str, dict[str, Any]] = {}
    ordered = tuple(sorted(roots, key=len, reverse=True))
    seen: dict[str, tuple[str, Path | None]] = {}
    evidence_cache: dict[str, Any] = {}
    if bindings is not None:
        old = db.execute(
            "select value from sync_config where key='local.project.evidence.v1'"
        ).fetchone()
        try:
            cached = json.loads(old[0]) if old else {}
        except ValueError:
            cached = {}
        root_key = wk.digest(json.dumps(ordered))
    for meta, file, cwd in rows:
        if cwd not in seen:
            seen[cwd] = (wk.project_scope(db, cwd), root_for(cwd))
        scope, root = seen[cwd]
        if scope in hidden or wk.directory_id(cwd) in hidden:
            continue
        checkout = wk.directory_id(root) if root else ""
        if checkout and "repository" in meta:
            origins.setdefault(checkout, set()).add(meta["repository"])
        if bindings is None:
            sid, parent, hits = evidence(file, ordered)
        else:
            stat = file.stat()
            token = wk.digest(f"{root_key}:{meta['key']}:{stat.st_size}:{stat.st_mtime_ns}")
            try:
                sid, parent, counts = cached[token]
                if not isinstance(sid, str) or not isinstance(parent, str):
                    raise ValueError
                hits = {ordered[int(i)]: int(v) for i, v in counts.items()}
            except (KeyError, IndexError, TypeError, AttributeError, ValueError):
                sid, parent, hits = evidence(file, ordered)
            evidence_cache[token] = [
                sid,
                parent,
                {str(ordered.index(k)): v for k, v in hits.items()},
            ]
        manual = db.execute(
            "select value from sync_config where key=?", (wk.binding_key(cwd, sid or meta["key"]),)
        ).fetchone()
        reason = ""
        target = ""
        direct = roots.get(normalized(cwd))
        repo = meta.get("repository")
        matches = {k for k, v in repos.items() if v == repo}
        local = roots.get(normalized(str(root))) if root else None
        scores: Counter[str] = Counter()
        for path, count in hits.items():
            scores[roots[path]] += count
        if manual:
            target = manual[0] if manual[0] in aliases and manual[0] not in hidden else ""
            reason = "手动指定" if target else "手动分离"
        elif scope in explicit:
            target, reason = scope, "已登记目录"
        elif len(scores) > 1 or (local and scores and local not in scores):
            reason = "涉及多个项目"
        elif repo and local and repos.get(local, repo) != repo:
            reason = "仓库来源已变化"
        elif local:
            target, reason = local, "Git 工作目录"
        elif repo and scores and any(t in repos and repos[t] != repo for t in scores):
            reason = "远端与操作项目不同"
        elif len(matches) == 1:
            target, reason = next(iter(matches)), "Git 远端匹配"
        elif scores and max(scores.values()) >= 2:
            target, reason = next(iter(scores)), "命令目录或文件修改"
        elif direct:
            target, reason = direct, "工作空间目录"
        elif catalog is None:
            aliases.setdefault(scope, meta["project"])
            target, reason = scope, "会话目录"
        row: dict[str, Any] = dict(
            meta,
            scope=target or scope,
            checkout=checkout,
            reason=reason,
            assigned=bool(target),
            parent=parent,
            binding=wk.binding_key(cwd, sid or meta["key"]),
            manual=bool(manual),
        )
        if sid:
            by_thread[sid] = row
        sessions.append(row)
    for row in sessions:
        ancestor = by_thread.get(row["parent"])
        for _ in range(8):
            if not ancestor or ancestor["reason"]:
                break
            ancestor = by_thread.get(ancestor["parent"])
        if not row["reason"] and ancestor and ancestor["assigned"]:
            row.update(scope=ancestor["scope"], assigned=True, reason="继承主会话")
    for row in sessions:
        row.pop("parent")
        if not row["reason"]:
            row["reason"] = "证据不足"
        binding = row.pop("binding")
        if row["assigned"] and row["reason"] != "会话目录":
            row["group"] = wk.digest("project:" + row["scope"])[:12]
        elif not row["assigned"] and row["reason"] != "证据不足":
            row["scope"] = wk.digest("isolated:" + binding)
            row["group"] = row["scope"][:12]
        if (
            bindings is not None
            and not row["manual"]
            and (row["assigned"] or row["reason"] != "证据不足")
        ):
            bindings["auto." + binding] = row["scope"]
        root_id = row.pop("checkout")
        if row["assigned"] and row["scope"] in repos:
            row.setdefault("repository", repos[row["scope"]])
        if root_id and "repository" not in row:
            found = origins.get(root_id, set())
            if len(found) <= 1:
                row["repository"] = next(iter(found), "local-" + root_id)
    labels = {
        k[len(PREFIX) :]: v
        for k, v in db.execute(
            "select key,value from sync_config where key glob ?", (PREFIX + "*",)
        )
    }
    names = {
        scope: labels.get(scope, name) for scope, name in aliases.items() if scope not in hidden
    }
    counts = Counter(names.values())
    projects = [
        dict(scope=scope, name=name if counts[name] == 1 else f"{name} · {scope[:8]}")
        for scope, name in names.items()
    ]
    for project in projects:
        scope = project["scope"]
        if spaces.get(scope):
            project["workspace"] = " · ".join(spaces[scope])
        folders = [Path(d).name for d, t in roots.items() if t == scope]
        if folders:
            project["folder"] = " · ".join(folders)
        if scope in repos:
            project["repository"] = repos[scope]
        if scope in labels:
            project["custom"] = labels[scope]
    if bindings is None:
        decorate(
            db,
            projects,
            roots,
            candidates,
            set(explicit),
        )
    if bindings is None:
        for p in projects:
            s = p["scope"]
            if "kind" not in p:
                mode = db.execute(
                    "select value from sync_config where key=?", ("local.card.mode." + s,)
                ).fetchone()
                if mode and mode[0] == "hidden":
                    p.update(kind="hidden", why="手动设置")
                custom = db.execute(
                    "select value from sync_config where key=?", ("local.card.summary." + s,)
                ).fetchone()
                if custom:
                    p.update(summary=custom[0], source="手动填写")
        # Auxiliary checkouts must not change a registered project's display name.
        active_names = Counter(
            names[p["scope"]] for p in projects if p.get("kind", "project") == "project"
        )
        for p in projects:
            label = names[p["scope"]]
            if p.get("kind", "project") == "project" and active_names[label] == 1:
                p["name"] = label
        learned = dict(
            db.execute("select key,value from sync_config where key glob 'local.learn.*'")
        )
        for project in projects:
            scope = project["scope"]
            for key in ("category", "summary", "related"):
                val = learned.get("local.learn." + key + "." + scope)
                if val:
                    project["ai_" + key] = val
    if bindings is not None:
        bindings["local.project.evidence.v1"] = json.dumps(evidence_cache)
    return sessions, projects


def known_scope(db: Connection, home: Path, scope: str) -> bool:
    return any(p["scope"] == scope for p in workspace_index(db, home)[1])


def set_label(db: Connection, home: Path, request: dict[str, Any]) -> dict[str, bool]:
    scope = request.get("scope")
    if not isinstance(scope, str):
        raise ValidationError("请选择项目")
    label = request.get("label")
    if (
        not isinstance(label, str)
        or len(label) > 40
        or not label.isprintable()
        or wk.SECRET.search(label)
        or wk.PRIVATE.search(label)
    ):
        raise ValidationError("请输入最多 40 字的项目名，不含敏感信息")
    label = label.strip()
    if label == "全局":
        raise ValidationError("请避开保留名称“全局”")
    with db:
        db.execute("begin immediate")
        _, projects = workspace_index(db, home)
        current = next((p for p in projects if p["scope"] == scope), None)
        if current is None or request.get("previous") != current.get("custom", ""):
            raise ValidationError("项目名称或目录已变化，请刷新")
        if label:
            if any(
                p["scope"] != scope and p["name"].casefold() == label.casefold() for p in projects
            ):
                raise ValidationError("其他项目正在使用这个名称")
            db.execute("insert or replace into sync_config values(?,?)", (PREFIX + scope, label))
        else:
            db.execute("delete from sync_config where key=?", (PREFIX + scope,))
    return dict(ok=True)


def refresh_bindings(db: Connection, home: Path) -> int:
    bindings: dict[str, str] = {}
    workspace_index(db, home, bindings)
    with db:
        db.execute("delete from sync_config where key glob 'auto.local.session.project.*'")
        db.executemany("insert or replace into sync_config values(?,?)", bindings.items())
    return len(bindings) - 1


def resolve_session(db: Connection, home: Path, key: str, cwd: str) -> str:
    for row in workspace_index(db, home)[0]:
        if row["key"] == key:
            return str(row["scope"])
    return wk.project_scope(db, cwd)


def assign(db: Connection, home: Path, request: dict[str, Any]) -> dict[str, bool]:
    key = request.get("key")
    target = request.get("scope")
    if not isinstance(key, str) or not isinstance(target, str):
        raise ValidationError("无效的会话或项目")
    rows, projects = workspace_index(db, home)
    row = next((r for r in rows if r["key"] == key), None)
    if not row or (target not in ("", "auto") and not any(p["scope"] == target for p in projects)):
        raise ValidationError("会话或项目已变化，请刷新")
    for meta, file, cwd in discover(home):
        if meta["key"] != key:
            continue
        sid = thread_id(file)
        name = wk.binding_key(cwd, sid or key)
        with db:
            db.execute("delete from sync_config where key=?", ("auto." + name,))
            if target == "auto":
                db.execute("delete from sync_config where key=?", (name,))
            else:
                db.execute("insert or replace into sync_config values(?,?)", (name, target))
        refresh_bindings(db, home)
        return {"ok": True}
    raise ValidationError("会话不可用")
