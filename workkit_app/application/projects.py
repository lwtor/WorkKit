"""Map known workspaces to UI labels without changing project bindings."""

from collections import Counter
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from workkit_app.application import sessions as wk
from workkit_app.diagnostics import ValidationError
from workkit_app.infrastructure.transcripts import discover

PREFIX = "local.project.label."


def workspace_index(
    db: Connection, home: Path
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Resolve directories once per snapshot. Explicit aliases take precedence."""
    aliases = {
        scope: name for name, scope in db.execute("select alias,scope from projects order by alias")
    }
    scopes: dict[str, str] = {}
    sessions: list[dict[str, Any]] = []
    for meta, _, cwd in discover(home):
        if cwd not in scopes:
            scopes[cwd] = wk.project_scope(db, cwd)
        scope = scopes[cwd]
        aliases.setdefault(scope, meta["project"])
        sessions.append(dict(meta, scope=scope))
    labels = {
        k[len(PREFIX) :]: v
        for k, v in db.execute(
            "select key,value from sync_config where key glob ?", (PREFIX + "*",)
        )
    }
    names = {scope: labels.get(scope, name) for scope, name in aliases.items()}
    counts = Counter(names.values())
    projects = [
        dict(scope=scope, name=name if counts[name] == 1 else f"{name} · {scope[:8]}")
        for scope, name in names.items()
    ]
    for project in projects:
        scope = project["scope"]
        if scope in labels:
            project["custom"] = labels[scope]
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
