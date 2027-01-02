"""Local feature pages with source fingerprints. No model calls on the prompt path."""

import ast
import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterator

from workkit_app.infrastructure.repository_scan import git

Page = dict[str, Any]
KEY = "local.wiki1."


def symbols(path: str, source: str) -> dict[str, int]:
    if path.endswith(".py"):
        try:
            return {
                n.name: n.lineno
                for n in ast.parse(source).body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            }
        except SyntaxError:
            return {}
    return {
        m[1]: i
        for i, line in enumerate(source.splitlines(), 1)
        if (m := re.match(r"^(?:export )?(?:async )?function\s+(\w+)", line))
    }


def compile_pages(
    root: Path, files: dict[str, tuple[str, str, str]], specs: list[Page]
) -> list[Page]:
    """A curated spec can narrow the entry points. Read only indexed Git blobs."""
    cache = {}
    pages = []
    for spec in specs:
        entries = []
        for ref in spec["refs"][:8]:
            path, _, name = ref.partition("::")
            if path not in files:
                raise ValueError("未索引路径 " + path)
            blob = files[path][0]
            if path not in cache:
                cache[path] = symbols(
                    path, git(root, "cat-file", "blob", blob).decode("utf8", "replace")
                )
            names = cache[path]
            if name and name not in names:
                raise ValueError("符号不存在 " + ref)
            entries.append(
                dict(
                    path=path,
                    blob=blob,
                    name=name,
                    line=names.get(name, 1),
                    symbols=list(names)[:100] if not name else [name],
                )
            )
        if entries:
            pages.append(
                dict(
                    reviewed=spec.get("reviewed", False),
                    id=spec["id"],
                    title=spec["title"][:80],
                    summary=spec["summary"][:220],
                    detail=spec["detail"][:700],
                    aliases=spec.get("aliases", "")[:240],
                    entries=entries,
                )
            )
    return pages


def pages_for(db: sqlite3.Connection, scope: str) -> list[Page]:
    row = db.execute("select value from sync_config where key=?", (KEY + scope,)).fetchone()
    if not row:
        return []
    pack = json.loads(row[0])
    heads = db.execute("select repo from repo_heads where scope=?", (scope,)).fetchall()
    if len(heads) != 1 or heads[0][0] != pack["repo"]:
        return []
    files = dict(
        db.execute(
            "select path,blob from repo_files where scope=? and repo=?", (scope, pack["repo"])
        )
    )
    return [
        dict(
            page,
            stale=any(files.get(r["path"]) != r["blob"] for r in page["entries"]),
            version=page.get("version", pack["rev"][:10]),
        )
        for page in pack["pages"]
    ]


def tokens(text: str) -> list[str]:
    parts = set()
    for word in re.findall(r"[a-z][a-z0-9_]*|[\u3400-\u9fff]+", text.lower()):
        if word.isascii():
            parts.update([word, *word.split("_")])
        else:
            parts.update(word[i : i + 2] for i in range(len(word) - 1))
    return sorted(
        x
        for x in parts
        if len(x) > 1
        and x
        not in {
            "如何",
            "怎么",
            "项目",
            "这个",
            "实现",
            "修改",
            "什么",
            "哪些",
            "功能",
            "帮我",
            "优化",
            "代码",
            "需要",
        }
    )


def search(pages: list[Page], query: str) -> list[Page]:
    terms = tokens(query[:300])[:60]
    if not terms:
        return []
    rows = []
    exact = {}
    for i, p in enumerate(pages):
        refs = p["entries"]
        names = {s.lower() for r in refs for s in [Path(r["path"]).stem, *r["symbols"]]}
        exact[i] = len(names.intersection(terms))
        rows.append(
            tuple(
                " ".join(tokens(x))
                for x in (
                    p["title"] + " " + p["aliases"],
                    " ".join(sorted(names)),
                    p["summary"],
                    p["detail"],
                )
            )
        )
    idx = sqlite3.connect(":memory:")
    try:
        idx.execute("create virtual table docs using fts5(title, symbols, summary, detail)")
        idx.executemany("insert into docs values(?,?,?,?)", rows)
        match = " OR ".join('"' + t + '"' for t in terms)
        scores = {
            i - 1: -v
            for i, v in idx.execute(
                "select rowid,bm25(docs,6,5,3,1) from docs where docs match ?", (match,)
            )
        }
    except sqlite3.OperationalError:
        scores = {
            i: len(set(" ".join(row).split()).intersection(terms)) for i, row in enumerate(rows)
        }
    finally:
        idx.close()
    return [
        pages[i]
        for i in sorted(scores, key=lambda i: (exact[i], scores[i]), reverse=True)
        if scores[i] or exact[i]
    ][:5]


def refs(page: Page) -> list[str]:
    return [
        r["path"] + ("::" + r["name"] if r["name"] else "") + ":" + str(r["line"])
        for r in page["entries"]
    ]


def context(pages: list[Page], query: str, overview: bool = False) -> list[str]:
    active = [p for p in pages if not p["stale"] and p.get("reviewed")]
    if not active:
        return [
            "源码入口（待核实） " + "，".join(refs(p))[:360]
            for p in search([x for x in pages if not x["stale"]], query)[:2]
        ]
    if overview and active:
        return ["功能目录（索引快照）：" + "、".join(p["title"] for p in active)[:440]]
    return [
        (
            "功能快照 · "
            + p["title"]
            + "："
            + p["summary"]
            + " "
            + p["detail"]
            + " 入口 "
            + "，".join(refs(p))
        )[:480]
        for p in search(active, query)[:2]
    ]


def module_specs(files: dict[str, tuple[str, str, str]]) -> Iterator[Page]:
    """Provide a navigation fallback on a new device without conversation history."""
    for path, (_, kind, _) in sorted(files.items()):
        if kind != "源码" or not path.endswith((".py", ".js")):
            continue
        if "tests" in Path(path).parts or Path(path).stem.startswith("_"):
            continue
        yield dict(
            id="module:" + path,
            title=Path(path).stem,
            summary=path,
            detail="仅从源码提取符号。功能说明尚未整理。",
            refs=[path],
        )


def previous_chapters(prior: Page, repo: str, files: dict[str, tuple[str, str]]) -> Iterator[Page]:
    """Compare original evidence, never rebase a historical claim onto new blobs."""
    if prior.get("repo") != repo:
        return
    for old in prior.get("pages", []):
        if not old["id"].startswith("reader:" + repo + ":overview:") or not old["entries"]:
            continue
        changes = []
        for entry in old["entries"]:
            path = entry["path"]
            if path not in files:
                changes.append("当前索引未收录 · " + path)
            elif entry["blob"] != files[path][0]:
                changes.append("已修改 · " + path + "\n" + files[path][1][:240])
        if old.get("automatic") and not changes:
            yield old
            continue
        yield dict(
            old,
            historical=True,
            stale=bool(changes),
            detail=(
                "以下来源已有变化，原说明仅作历史参考。\n" + "\n".join(changes)
                if changes
                else "直接引用的文件未变。间接依赖和运行行为尚未重新验证。"
            ),
        )


def update_local(db: sqlite3.Connection, scope: str) -> int:
    """Derive a local reading index from committed files and accepted notes only."""
    from workkit_app.application import knowledge_events, project_portrait
    from workkit_app.domain.distill import evidence_label
    from workkit_app.domain.identity import digest

    if not project_portrait.enabled(db, scope):
        return 0
    heads = db.execute("select repo,revision from repo_heads where scope=?", (scope,)).fetchall()
    if len(heads) != 1:
        return 0
    repo, rev = heads[0]
    notes = db.execute(
        """select e.id,e.body,k.seq from events e join knowledge_status k on k.ref=e.id
        where e.scope=? and e.kind='项目知识' and k.active=1 order by e.id desc limit 100""",
        (scope,),
    ).fetchall()
    run = {}
    if db.execute(
        "select 1 from sqlite_master where type='table' and name='learn_settings'"
    ).fetchone():
        row = db.execute(
            "select v from learn_settings where k=?", ("trace.tests." + scope,)
        ).fetchone()
        if row:
            data = json.loads(row[0])
            if data.get("repo") == repo and data.get("revision") == rev:
                run = data.get("cases", {})
    portrait = project_portrait.read(db, scope)
    doc = db.execute(
        "select path,blob,summary from repo_files where scope=? and repo=? and kind='项目概览' limit 1",
        (scope, repo),
    ).fetchone()
    bindings = project_portrait.value(db, "local.bindings2." + scope + "." + repo) or {}
    stamp = digest(json.dumps([4, repo, rev, notes, run, portrait, doc, bindings], sort_keys=True))
    key = "local.reader." + scope
    prior = project_portrait.value(db, key) or {}
    if prior.get("stamp") == stamp:
        return 0
    pages = []
    files = {
        p: (b, s)
        for p, b, s in db.execute(
            "select path,blob,summary from repo_files where scope=? and repo=? and kind='源码' order by path",
            (scope, repo),
        )
    }

    def add(
        uid: str,
        group: str,
        title: str,
        summary: str,
        detail: str,
        paths: list[str],
        kind: str,
        proof: list[str],
        result: str | None = None,
    ) -> None:
        entries = [
            dict(path=p, blob=files[p][0], name="", line=1, symbols=[]) for p in paths if p in files
        ]
        page = dict(
            id="reader:" + repo + ":" + uid,
            title=title,
            summary=summary,
            detail=detail,
            entries=entries,
            group=group,
            version=rev[:10],
            aliases="",
            reviewed=False,
            stale=False,
        )
        knowledge_events.record_page(db, scope, rev, page, kind, proof, result)
        pages.append(page)

    if doc:
        files[doc[0]] = (doc[1], "")
        for section, lines in json.loads(doc[2]).items():
            for line in lines:
                title, _, body = line.partition("｜")
                add(
                    "doc:" + digest(section + title),
                    section,
                    title if body else section,
                    body or title,
                    "来自项目说明文档，不能代替运行验证。",
                    [doc[0]],
                    "功能",
                    [],
                )
        del files[doc[0]]
    for section, lines in ({} if doc else portrait.get("sections", {})).items():
        for n, line in enumerate(lines):
            title, _, body = line.partition("｜")
            paths = portrait["links"][section][n]
            if paths and all(p in files for p in paths):
                add(
                    "overview:" + digest(section + title),
                    section,
                    title if body else section,
                    body or title,
                    "根据已提交源码归纳，未验证运行结果。",
                    paths,
                    "功能",
                    [],
                )
    if not doc and not portrait and project_portrait.value(db, project_portrait.KEY + scope):
        pages.extend(previous_chapters(prior, repo, files))
    # Keep conversation-discovered topics independent of the overview's lifetime.
    topics = [x for x in prior.get("pages", []) if x.get("progressive")]
    if topics:
        existing = {x["id"] for x in pages}
        pages.extend(
            x
            for x in previous_chapters(dict(prior, pages=topics), repo, files)
            if x["id"] not in existing
        )
    for path, data in bindings.items():
        if path not in files:
            continue
        for subject in sorted({row[0] for row in data.get("counts", [])}):
            rows = [r for r in data.get("counts", []) if r[0] == subject]
            if len({r[2] for r in rows}) < 2:
                continue
            entries = [
                dict(path=path, blob=files[path][0], name=field, line=n, symbols=[])
                for _, _, field, n in rows
            ]
            model = path.removesuffix("Screen.kt") + "ViewModel.kt"
            writes = (
                bindings.get(model, {}).get("writes", {})
                if path.endswith("Screen.kt") and model in files
                else {}
            )
            trace = []
            for _, label, field, _ in rows:
                field_name = field.split(".")[-2]
                if field_name in writes:
                    value, n = writes[field_name]
                    entries.append(
                        dict(path=model, blob=files[model][0], name=field_name, line=n, symbols=[])
                    )
                    trace.append(
                        f"「{label}」的同名字段 {field_name} 在 {Path(model).name}:{n} 写入 {value}"
                    )
            pages.append(
                dict(
                    id="reader:" + repo + ":binding:" + digest(path + subject),
                    binding=True,
                    group="业务流程",
                    title=subject + "的数量如何计算",
                    aliases=subject,
                    summary="；".join(
                        f"「{label}」统计 {field.rsplit('.', 1)[0]} 的条目数"
                        for _, label, field, _ in rows
                    ),
                    detail="。".join(
                        trace + ["根据提交中的界面绑定整理，实际数量需在运行时确认。"]
                    ),
                    entries=entries,
                    version=rev[:10],
                    reviewed=False,
                    stale=False,
                )
            )
            knowledge_events.record_page(db, scope, rev, pages[-1])
    from workkit_app.application import selection_pages

    for selection in selection_pages.pages(repo, rev, bindings, files):
        pages.append(selection)
        knowledge_events.record_page(db, scope, rev, selection)
    if prior.get("repo") == repo:
        active_ids = {page["id"] for page in pages}
        for previous in prior.get("pages", []):
            if previous.get("binding") and previous["id"] not in active_ids:
                pages.append(dict(previous, stale=True))
    for ref, body, seq in notes:
        field, _, text = body.partition("：")
        label = evidence_label(body)
        add(
            "note:" + str(ref),
            "会话沉淀",
            field or "项目条目",
            text or body,
            label or "会话依据，需结合实现核对。",
            [],
            "条目",
            [f"note:{ref}:{seq}"],
        )
    for case, code in sorted(run.items())[:100]:
        status = {0: "通过", 2: "失败"}.get(code, "未验证")
        add(
            "case:" + digest(case),
            "测试记录",
            case,
            status,
            "仅反映此提交导入的测试报告。",
            [],
            "验证",
            [rev + ":" + case],
            status,
        )
    groups: dict[str, list[str]] = {}
    for path in files:
        if "tests" not in Path(path).parts and not Path(path).name.startswith("_"):
            groups.setdefault(str(Path(path).parent), []).append(path)
    for folder, paths in list(groups.items())[:80]:
        add(
            "dir:" + folder,
            "源码目录",
            folder if folder != "." else "根目录",
            f"{len(paths)} 个索引文件",
            "\n".join(p + " · " + files[p][1][:180] for p in paths[:24]),
            paths[:24],
            "模块",
            [],
        )
    db.execute(
        "insert or replace into sync_config values(?,?)",
        (key, json.dumps(dict(stamp=stamp, repo=repo, rev=rev, pages=pages), ensure_ascii=False)),
    )
    return len(pages)


def reader_pages(db: sqlite3.Connection, scope: str) -> list[Page]:
    from workkit_app.application import project_portrait

    if not project_portrait.enabled(db, scope):
        return []
    with db:
        if not db.in_transaction:
            db.execute("begin immediate")
        update_local(db, scope)
        pack = project_portrait.value(db, "local.reader." + scope)
        heads = db.execute(
            "select repo,revision from repo_heads where scope=?", (scope,)
        ).fetchall()
        if not pack or heads != [(pack["repo"], pack["rev"])]:
            return []
        from workkit_app.application import knowledge_events

        for page in pack["pages"]:
            if page.get("binding") or page["id"].startswith(
                "reader:" + pack["repo"] + ":overview:"
            ):
                page["evolution"] = [
                    dict(commit=r["commit"][:10], summary=r["summary"], rules=r.get("rules", []))
                    for r in knowledge_events.history(db, scope, page["id"])[-6:-1]
                ]
        return list(pack["pages"])


def shelf(db: sqlite3.Connection, scope: str) -> dict[str, Any]:
    """Project cards only read published summaries. Never rebuild on dashboard polling."""
    from workkit_app.application import project_portrait

    heads = db.execute(
        "select repo,revision,commits from repo_heads where scope=?", (scope,)
    ).fetchall()
    if not project_portrait.enabled(db, scope):
        return dict(chapters=[], commits=[])
    pages = pages_for(db, scope)
    if len(heads) == 1:
        pack = project_portrait.value(db, "local.reader." + scope)
        if pack and (pack["repo"], pack["rev"]) == tuple(heads[0][:2]):
            prefix = f"reader:{pack['repo']}:note:"
            active = {
                prefix + str(ref): body.partition("：")[2] or body
                for ref, body in db.execute(
                    """select e.id,e.body from events e join knowledge_status k on k.ref=e.id
                    where e.scope=? and e.kind='项目知识' and k.active=1""",
                    (scope,),
                )
            }
            pages.extend(
                p
                for p in pack["pages"]
                if not p["id"].startswith(prefix) or active.get(p["id"]) == p["summary"]
            )
    return dict(
        chapters=[
            dict(
                id=p["id"],
                title=p["title"],
                group=p.get("group", ""),
                summary=p.get("summary", ""),
                old=bool(p.get("stale") or p.get("historical")),
            )
            for p in pages
        ],
        commits=[c for _, _, raw in heads for c in json.loads(raw)[:4]][:4],
    )
