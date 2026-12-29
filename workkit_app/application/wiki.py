"""Local feature pages with source fingerprints. No model calls on the prompt path."""

import ast
import json
import re
import sqlite3
from pathlib import Path

from workkit_app.infrastructure.repository_scan import git

KEY = "local.wiki1."


def symbols(path, source):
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


def compile_pages(root, files, specs):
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


def pages_for(db, scope):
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


def tokens(text):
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


def search(pages, query):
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


def refs(page):
    return [
        r["path"] + ("::" + r["name"] if r["name"] else "") + ":" + str(r["line"])
        for r in page["entries"]
    ]


def context(pages, query, overview=False):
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


def module_specs(files):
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


def main():
    import argparse

    from workkit_app.application import repo_knowledge, sessions
    from workkit_app.application import traceability as t
    from workkit_app.infrastructure.repository_identity import repository_key
    from workkit_app.paths import codex_home

    parser = argparse.ArgumentParser()
    parser.add_argument("op", choices=["build", "search", "overview", "read", "context"])
    parser.add_argument("arg", nargs="?", default="")
    args = parser.parse_args()
    root = Path.cwd()
    db = sessions.open_db()
    scope = sessions.project_scope(db, str(root))
    repo, rev, files = t.inventory(db, scope)
    if not repo or repo != repository_key(str(root)):
        raise SystemExit("请在已关联且已索引的单仓库项目根目录运行")
    if args.op == "build":
        if not repo_knowledge.refresh(db, scope, str(root), explicit=True).get("revision"):
            raise SystemExit("索引刷新失败")
        repo, rev, files = t.inventory(db, scope)
        trace = t.view(db, codex_home(), scope)
        prior = {p["id"]: p for p in pages_for(db, scope)}
        if args.arg:
            specs = json.loads(Path(args.arg).read_text("utf8"))
        else:
            specs = [
                dict(
                    id=a["id"],
                    title=a["title"],
                    summary=a["goal"],
                    detail="历史分析，需核实：" + a["assessment"],
                    refs=a["paths"],
                )
                for a in trace["items"]
                if a["paths"]
                and a["id"] not in prior
                and a["status"] not in ("关联文件变化", "历史要求待更新")
            ]
        if not args.arg and not specs and not prior:
            from itertools import islice

            specs = list(islice(module_specs(files), 100))
        new = compile_pages(root, files, specs)
        if not new:
            raise SystemExit("没有新的可定位功能，保留原索引")
        for page in prior.values():
            page.setdefault("version", rev[:10])
        if args.arg:
            prior = {k: v for k, v in prior.items() if not k.startswith("module:")}
        prior.update({p["id"]: p for p in new})
        with db:
            db.execute(
                "insert or replace into sync_config values(?,?)",
                (
                    KEY + scope,
                    json.dumps(
                        dict(repo=repo, rev=rev, pages=list(prior.values())), ensure_ascii=False
                    ),
                ),
            )
        print("功能页", len(prior), "本次生成", len(new), rev[:10])
        return
    pages = pages_for(db, scope)
    if git(root, "rev-parse", "HEAD").decode().strip() != rev:
        for page in pages:
            page["stale"] = True
    if args.op == "context":
        print("\n".join(context(pages, args.arg)))
    else:
        matches = pages if args.op == "overview" else search(pages, args.arg)
        for p in matches:
            print(("待核验 " if p["stale"] else "") + p["title"], p["summary"])
            if args.op == "read":
                print(p["detail"])
            if args.op != "overview":
                print(*refs(p), sep="\n")


if __name__ == "__main__":
    main()
