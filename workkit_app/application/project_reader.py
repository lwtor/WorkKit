"""One published view per project, shared by navigation, search and recall."""

import json
import re
from pathlib import PurePosixPath
from sqlite3 import Connection
from typing import Any

from workkit_app.application import project_portrait as portrait
from workkit_app.application import wiki
from workkit_app.application.records import task_page
from workkit_app.domain.identity import digest

Row = dict[str, Any]
MATERIAL = {"源码目录", "会话沉淀", "测试记录", "尚未完成"}


def published(db: Connection, scope: str) -> Row:
    if not portrait.enabled(db, scope):
        return {}
    heads = db.execute(
        "select repo,revision,commits from repo_heads where scope=?", (scope,)
    ).fetchall()
    if len(heads) != 1:
        return {}
    repo, rev, commits = heads[0]
    pack = portrait.value(db, "local.reader." + scope) or {}
    pages = pack.get("pages", []) if (pack.get("repo"), pack.get("rev")) == (repo, rev) else []
    current = [p for p in pages if not p.get("stale") and p.get("group") not in MATERIAL]
    return dict(repo=repo, rev=rev, commits=json.loads(commits), pages=current)


def catalog(db: Connection, projects: list[Row]) -> list[Row]:
    result = []
    for p in projects:
        if p.get("kind", "project") != "project":
            continue
        scope = p["scope"]
        state = published(db, scope)
        purpose = next((x["summary"] for x in state.get("pages", []) if x["group"] == "用途"), "")
        summary = p.get("summary", "")
        if p.get("source") != "手动填写":
            summary = purpose or summary
        result.append(
            dict(
                scope=scope,
                name=p["name"],
                summary=summary,
                recent=next(iter(state.get("commits", [])), ""),
                workspace=p.get("workspace", ""),
            )
        )
    return result


def candidates(db: Connection, scope: str, state: Row) -> dict[str, list[Row]]:
    """Only read citations for directly linked paths and unambiguous matching test names."""
    if not state:
        return {}
    notes = portrait.value(db, "local.citations." + scope + "." + state["repo"]) or {}
    sources = {r["path"] for page in state["pages"] for r in page["entries"]}
    names: dict[str, list[str]] = {}
    for path, kind in db.execute(
        "select path,kind from repo_files where scope=? and repo=?", (scope, state["repo"])
    ):
        if kind == "源码":
            names.setdefault(PurePosixPath(path).stem, []).append(path)
    result: dict[str, list[Row]] = {}
    for path, snippets in notes.items():
        key = path
        if path not in sources:
            stem = PurePosixPath(path).stem
            name = re.sub(r"^test_|(?:_test|\.test|\.spec)$", "", stem)
            matches = names.get(name, [])
            if name == stem or len(matches) != 1 or matches[0] not in sources:
                continue
            key = matches[0]
        result.setdefault(key, []).extend(
            dict(path=path, line=n, text=text, test=key != path) for n, text in snippets
        )
    return result


def related(page: Row, pages: list[Row]) -> list[Row]:
    files = {r["path"] for r in page["entries"] if r["path"] != "docs/PROJECT.md"}
    ranked = []
    for other in pages:
        if other is page or other["group"] in ("用途", page["group"]):
            continue
        common = sorted(files.intersection(r["path"] for r in other["entries"]))
        if common:
            ranked.append(dict(key=other["key"], shared=common))
    return sorted(ranked, key=lambda r: -len(r["shared"]))[:5]


def read(db: Connection, scope: str) -> Row:
    if not portrait.enabled(db, scope):
        return dict(status="disabled", scope=scope)
    pages = wiki.reader_pages(db, scope)
    state = published(db, scope)
    if not state:
        return dict(status="empty", scope=scope, tasks=task_page(db, dict(scope=scope))["rows"])
    notes = candidates(db, scope, state)
    sections: list[Row] = []
    history = []
    pending = []
    for page in pages + wiki.pages_for(db, scope):
        group = page.get("group") or "已实现"
        if group == "源码目录" or (not page.get("group") and not page.get("reviewed")):
            continue
        key = digest(page["id"])[:24]
        item = dict(
            key=key,
            title=page["title"],
            group=group,
            summary=page["summary"],
            version=page.get("version", ""),
            detail=page.get("detail", ""),
            entries=[{k: r.get(k) for k in ("path", "line", "name")} for r in page["entries"]],
            evolution=page.get("evolution", []),
            rules=page.get("rules", []),
        )
        if page.get("stale") or group in ("会话沉淀", "测试记录"):
            item["old"] = bool(page.get("stale"))
            history.append(item)
        elif group == "尚未完成":
            pending.append(item)
        else:
            item["carried"] = bool(page.get("historical"))
            sections.append(item)
    for page in sections:
        page["related"] = related(page, sections)
    return dict(
        scope=scope,
        status="ready",
        revision=state["rev"][:10],
        sections=sections,
        history=history,
        pending=pending,
        commits=state["commits"],
        citations=notes,
        tasks=task_page(db, dict(scope=scope))["rows"],
    )
