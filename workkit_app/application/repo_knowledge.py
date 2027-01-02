"""Incremental, project-bound evidence from Git commits."""

import json
import re
import subprocess
import time
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from workkit_app.application import code_guides, project_portrait
from workkit_app.domain.identity import digest
from workkit_app.domain.recall import query_terms, terms
from workkit_app.infrastructure.repository_identity import repository_key, root_for
from workkit_app.infrastructure.repository_scan import git, scan
from workkit_app.infrastructure.source_graph import edges


def implementation(path: str) -> bool:
    """Exclude fixtures, build tooling and tests from automatic business topics."""
    return not re.search(
        r"(?i)(?:^|/)(?:androidTest|tests?|fixtures?|build-logic|generated|benchmarks?)(?:/|$)|"
        r"(?:(?-i:Tests?)|_tests?|[.]spec|[.]test)[.][^.]+$|(?:^|/)test_|[.]gradle(?:[.]kts)?$",
        path,
    )


def record_delta(
    db: Connection,
    scope: str,
    repo: str,
    before: str,
    after: str,
    old: dict[str, str],
    blobs: dict[str, str],
) -> None:
    groups = {
        "新增": blobs.keys() - old.keys(),
        "修改": {p for p in old.keys() & blobs.keys() if old[p] != blobs[p]},
        "删除": old.keys() - blobs.keys(),
    }
    paths = set().union(*groups.values())
    links = project_portrait.read(db, scope).get("links", {})
    affected = [k for k, rows in links.items() if any(paths.intersection(row) for row in rows)]
    delta = dict(
        before=before[:10],
        after=after[:10],
        affected=affected,
        groups=[dict(label=k, count=len(v), paths=sorted(v)[:12]) for k, v in groups.items() if v],
        topics=sorted(
            p
            for p in groups["新增"] | groups["修改"]
            if implementation(p) and not p.endswith(".md")
        )[:12],
    )
    db.execute(
        "insert or replace into sync_config values(?,?)",
        ("local.delta." + scope + "." + repo, json.dumps(delta, ensure_ascii=False)),
    )


def refresh(db: Connection, scope: str, cwd: str, *, explicit: bool = False) -> dict[str, Any]:
    root = root_for(cwd)
    if not root:
        return {}
    if not explicit and not db.execute("select 1 from projects where scope=?", (scope,)).fetchone():
        return {}
    try:
        repo = repository_key(str(root)) or digest(str(root))
        rev = git(root, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        row = db.execute(
            "select revision from repo_heads where scope=? and repo=?", (scope, repo)
        ).fetchone()
        marker = "local.graph7." + scope + "." + repo
        current = db.execute("select value from sync_config where key=?", (marker,)).fetchone()
        note_key = "local.citations." + scope + "." + repo
        ui_key = "local.bindings2." + scope + "." + repo
        ready = db.execute("select 1 from sync_config where key=?", (ui_key,)).fetchone()
        citations = project_portrait.value(db, note_key) if ready else None
        if current and row and row[0] == rev and citations is not None:
            return dict(revision=rev[:10], changed=0)
        old = dict(
            db.execute("select path,blob from repo_files where scope=? and repo=?", (scope, repo))
        )
        graph = json.loads(current[0]) if current else {}
        indexed = current and citations is not None
        notes = citations or {}
        blobs, changes, commits = scan(root, rev, old if indexed else {}, graph, notes)
        # A format upgrade must not invalidate unmodified guides.
        if current and not indexed:
            changes = {p: v for p, v in changes.items() if blobs[p] != old.get(p)}
        removed = old.keys() - blobs.keys()
        for path in removed:
            graph.pop(path, None)
            notes.pop(path, None)
        with db:
            db.execute("begin immediate")
            if (
                db.execute(
                    "select revision from repo_heads where scope=? and repo=?", (scope, repo)
                ).fetchone()
                != row
            ):
                return dict(skipped="其他会话已更新")
            if row and row[0] != rev:
                if project_portrait.read(db, scope):
                    # Save original reference fingerprints even if the reader was never opened.
                    from workkit_app.application import wiki

                    wiki.update_local(db, scope)
                record_delta(db, scope, repo, row[0], rev, old, blobs)
            previous = code_guides.read(db, scope)
            code_guides.bind(db, scope, previous)
            changed = {p for p in changes if old.get(p) != blobs[p]} | removed
            legacy = "local.graph3." + scope + "." + repo
            prior = (
                current
                or db.execute("select value from sync_config where key=?", (legacy,)).fetchone()
            )
            prior_edges = edges(json.loads(prior[0])) if previous and prior else []
            db.execute("delete from sync_config where key=?", (legacy,))
            db.execute(
                "insert or replace into sync_config values(?,?)", (marker, json.dumps(graph))
            )
            db.execute(
                "insert or replace into sync_config values(?,?)",
                (note_key, json.dumps(notes, ensure_ascii=False)),
            )
            bindings = {
                path: node["bindings"]
                for path, node in graph.items()
                if node.get("bindings") and implementation(path)
            }
            db.execute(
                "insert or replace into sync_config values(?,?)",
                (ui_key, json.dumps(bindings, ensure_ascii=False)),
            )
            db.executemany(
                "delete from repo_files where scope=? and repo=? and path=?",
                [(scope, repo, path) for path in removed],
            )
            db.executemany(
                "insert or replace into repo_files values(?,?,?,?,?,?)",
                [
                    (scope, repo, path, blobs[path], kind, summary)
                    for path, (kind, summary) in changes.items()
                ],
            )
            db.execute(
                "insert or replace into repo_heads values(?,?,?,?,?,?)",
                (
                    scope,
                    repo,
                    rev,
                    int(time.time()),
                    root.name,
                    json.dumps(commits, ensure_ascii=False),
                ),
            )
            if previous:
                code_guides.invalidate(
                    db, scope, previous, changed, prior_edges + edges(graph), repo
                )
        return dict(revision=rev[:10], files=len(blobs), changed=len(changes), removed=len(removed))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return dict(error=type(exc).__name__)


def relations(db: Connection, scope: str) -> list[str]:
    return [
        edge
        for (raw,) in db.execute(
            "select value from sync_config join repo_heads on key='local.graph7.'||scope||'.'||repo where scope=?",
            (scope,),
        )
        for edge in edges(json.loads(raw))
    ][:5000]


def lookup(db: Connection, scope: str, query: str, overview: bool = False) -> list[str]:
    terms_in = set(query_terms(query)) - {
        "开发",
        "项目",
        "使用",
        "这个",
        "什么",
        "如何",
        "工作",
        "需要",
        "技术",
        "实现",
        "其他",
        "直接",
        "app",
    }
    if "发布" in terms_in:
        terms_in.add("release")
    if "更新" in terms_in and ("版本" in terms_in or "app" in query.lower()):
        terms_in.add("update")
    results = []
    from workkit_app.application import project_reader

    business_match = False
    pack = project_reader.published(db, scope)
    if pack:
        if not overview and terms_in:
            locations = project_reader.citation_locations(db, scope, pack, query)
            if locations:
                results.append(
                    (
                        49,
                        "代码线索（注释或测试，需核对） "
                        + pack["rev"][:10]
                        + " · "
                        + "、".join(locations),
                    )
                )
        bindings = project_portrait.value(db, "local.bindings2." + scope + "." + pack["repo"]) or {}
        for path, data in bindings.items():
            for condition, message, line in data.get("failures", []):
                if len(terms_in & terms(message)) >= 2 and any(
                    t in query and t in message for t in ("超时", "失败", "不可用", "未安装")
                ):
                    results.append(
                        (
                            76,
                            f"异常映射（非故障诊断） {condition} 对应「{message}」 · {path}:{line}",
                        )
                    )
        for p in pack["pages"]:
            if p.get("selection"):
                action = p["selection"]
                if p["aliases"] in query and (
                    action in query
                    or (action == "搜索" and re.search("找不到|找到|搜不到|搜出|查不到", query))
                ):
                    business_match = True
                    refs = "、".join(
                        Path(x["path"]).name + ":" + str(x["line"]) for x in p["entries"]
                    )
                    results.append(
                        (84, f"筛选规则（静态推断） {p['title']} · {p['summary']} · {refs}")
                    )
                continue
            if p.get("binding"):
                subject = p["aliases"]
                specific = len(terms_in & terms(subject + " " + p["summary"])) >= 2
                counted = re.search(r"[0-9]+\s*个\s*([一-鿿])", query)
                unique = (
                    counted
                    and subject.endswith(counted[1])
                    and sum(
                        bool(
                            x.get("binding")
                            and not x.get("selection")
                            and x["aliases"].endswith(counted[1])
                        )
                        for x in pack["pages"]
                    )
                    == 1
                )
                if subject in query or specific or unique:
                    business_match = True
                    locations = "、".join(
                        Path(x["path"]).name + ":" + str(x["line"]) for x in p["entries"][:6]
                    )
                    results.append(
                        (73, f"界面计数（未实测） {p['title']} · {p['summary']} · {locations}")
                    )
                continue
            rules = "。".join(x["when"] + "，" + x["outcome"] for x in p.get("rules", []))
            hits = terms_in & terms(p["title"] + " " + p["summary"] + " " + rules)
            if p.get("automatic"):
                hits -= {
                    "页面",
                    "重新",
                    "打开",
                    "当前",
                    "返回",
                    "结果",
                    "是否",
                    "怎么",
                    "可以",
                    "支持",
                }
            if len(hits) >= 2 or p["title"] in query:
                label = "AI 差异归纳（未实测）" if p.get("automatic") else "项目章节（未实测）"
                if p.get("historical"):
                    label = "原版本说明（直接来源未变，未复测）"
                results.append(
                    (
                        50 + len(hits) * 4,
                        f"{label} {p['version']} · {p['title']}：{p['summary']} {rules}"[:350],
                    )
                )
    for section, lines in project_portrait.read(db, scope).get("sections", {}).items():
        hits = terms_in & terms(section + " " + " ".join(lines))
        if section in query or overview or len(hits) >= 2:
            results.append(
                (
                    110
                    if section in query
                    else 105
                    if overview and section == "用途"
                    else 30 + len(hits),
                    "AI 项目概览 · " + section + "：" + "；".join(lines)[:360],
                )
            )
    for item in code_guides.read(db, scope):
        hits = terms_in & terms(item["title"] + " " + item["body"])
        if overview or hits:
            results.append(
                (
                    35 + len(hits) * 3,
                    "AI 导读（源码推断） · "
                    + item["title"]
                    + "："
                    + item["body"]
                    + " · "
                    + item["links"][0],
                )
            )
    if re.search("调用|引用|导入|依赖|caller", query, re.I):
        tokens = re.findall(r"[a-zA-Z_]\w*(?:\.\w+)*", query, re.ASCII)
        for edge in relations(db, scope):
            if any(
                re.search(r"(?<![a-zA-Z_])" + re.escape(t) + r"(?![a-zA-Z_])", edge, re.I)
                for t in tokens
            ):
                destination = edge.rpartition(" · ")[2].casefold()
                exact = any(destination == t.casefold() for t in tokens)
                method = any(destination.endswith("." + t.casefold()) for t in tokens)
                results.append((140 if exact else 120 if method else 90, edge))
    for path, kind, summary, rev in db.execute(
        """select f.path,f.kind,f.summary,h.revision from repo_files f join repo_heads h using(scope,repo)
       where f.scope=? and f.summary!='' order by f.path limit 4000""",
        (scope,),
    ):
        if kind == "项目概览":
            for section, rows in json.loads(summary).items():
                hits = terms_in & terms(section + " " + " ".join(rows))
                if section in query or (overview and section == "用途") or len(hits) >= 2:
                    score = (
                        105
                        if section in query or (overview and section == "用途")
                        else len(hits) + 20
                    )
                    results.append(
                        (score, f"项目概览 {rev[:8]} · {section}：" + "；".join(rows)[:320])
                    )
            continue
        # Match source identifiers such as ReleaseChannel without substring hits.
        words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", path.rsplit("/", 1)[-1])
        identifiers = {w.lower() for w in re.findall(r"[A-Za-z]{5,}", words)}
        common = terms_in & (terms(path + " " + summary) | identifiers)
        if kind == "知识":
            title = summary.split(" · ")[0]
            hit = terms_in & terms(title)
            if hit or (overview and "项目架构" in title):
                priority = (
                    100 if overview and "项目架构" in title else 40 + len(hit) * 4 + len(common)
                )
                results.append((priority, f"项目导读 {rev[:8]} · {path}：{summary}"))
                continue
        if (
            not overview
            and path.endswith(".md")
            and business_match
            and not any(t in path.lower() for t in common)
        ):
            continue
        score = len(common) + sum(3 for t in common if t in path.lower())
        if "release" in terms_in and "release" not in common and common == {"github"}:
            continue
        if overview and path in ("README.md", "docs/ARCHITECTURE.md", "requirements.txt"):
            score += 30
        if score >= 2 or any(t.isascii() for t in common):
            results.append((score, f"仓库依据 {rev[:8]} · {path}：{summary[:190]}"))
    return [line for _, line in sorted(results, reverse=True)[:3]]


def overview(db: Connection) -> dict[str, dict[str, int]]:
    info: dict[str, dict[str, int]] = {}
    for scope, kind, total in db.execute("""
    select scope,'notes',count(*) from events join knowledge_status on ref=events.id where active=1 and kind='项目知识' group by scope
    union all select scope,'files',count(*) from repo_files group by scope
    union all select scope,'tasks',count(*) from task_index where archived=0 group by scope
    """):
        info.setdefault(scope, {})[kind] = total
    return info


def catalog(db: Connection, scope: str) -> dict[str, Any]:
    heads = [
        dict(
            name=name,
            revision=revision[:8],
            commits=json.loads(commits),
            delta=project_portrait.value(db, "local.delta." + scope + "." + repo),
        )
        for name, revision, commits, repo in db.execute(
            "select name,revision,commits,repo from repo_heads where scope=?", (scope,)
        )
    ]
    files = [
        dict(path=path, kind=kind, summary=summary, repo=repo)
        for path, kind, summary, repo in db.execute(
            "select path,kind,summary,repo from repo_files where scope=? order by kind='知识' desc,path limit 4000",
            (scope,),
        )
    ]
    by_path = {(f["repo"], f["path"]): f["summary"] for f in files}
    guides = code_guides.read(db, scope)
    for file in files:
        if file["kind"] != "知识":
            continue
        title, body, refs = file["summary"].split(" · ", 2)
        links = []
        for ref in refs.removeprefix("入口：").split():
            path, _, symbol = ref.partition("#")
            match = re.search(
                r"(?:^| · )" + re.escape(symbol) + r":(\d+)(?: · |$)",
                by_path.get((file["repo"], path), ""),
            )
            links.append(f"{path}:{match[1]} · {symbol}" if match else ref + "（待核对）")
        guides.append(dict(title=title, body=body, links=links, path=file["path"]))
    portrait = project_portrait.read(db, scope)
    status = ""
    if not heads:
        status = "等待首次源码索引。请在 Git 项目根目录正常开发。"
    elif len(heads) > 1:
        status = "关联了多个仓库，暂不自动合并概览。"
    elif not portrait:
        if project_portrait.value(db, project_portrait.KEY + scope):
            status = "源码版本已变化，旧概览已失效。"
        else:
            status = "当前版本尚无 AI 概览。"
        if not project_portrait.enabled(db, scope):
            status += "此项目已暂停自动提炼。"
    return dict(
        portrait=portrait,
        overview_status=status,
        heads=heads,
        files=files,
        guides=guides,
        outdated=list(code_guides.stale(db, scope)),
        relations=relations(db, scope),
    )
