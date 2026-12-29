"""Generate the local Wiki or retrieve a source-bound context."""

import json
from pathlib import Path

from workkit_app.application.wiki import (
    KEY,
    compile_pages,
    context,
    module_specs,
    pages_for,
    refs,
    search,
)
from workkit_app.infrastructure.repository_scan import git


def main():
    import argparse

    from workkit_app.application import repo_knowledge, sessions
    from workkit_app.application import traceability as t
    from workkit_app.infrastructure.repository_identity import repository_key
    from workkit_app.paths import codex_home

    parser = argparse.ArgumentParser()
    parser.add_argument("op", choices=["packet", "build", "search", "overview", "read", "context"])
    parser.add_argument("arg", nargs="?", default="")
    args = parser.parse_args()
    root = Path.cwd()
    db = sessions.open_db()
    scope = sessions.project_scope(db, str(root))
    repo, rev, files = t.inventory(db, scope)
    if not repo or repo != repository_key(str(root)):
        raise SystemExit("请在已关联且已索引的单仓库项目根目录运行")
    if args.op in ("build", "packet"):
        if not repo_knowledge.refresh(db, scope, str(root), explicit=True).get("revision"):
            raise SystemExit("索引刷新失败")
        repo, rev, files = t.inventory(db, scope)
        trace = t.view(db, codex_home(), scope)
        if args.op == "packet":
            print(
                json.dumps(
                    dict(
                        revision=rev,
                        features=[
                            {
                                k: a[k]
                                for k in ("id", "title", "goal", "assessment", "paths", "status")
                            }
                            for a in trace["items"]
                        ],
                        modules=[
                            path
                            for path, (_, kind, _) in files.items()
                            if kind == "源码" and not path.startswith("tests/")
                        ][:250],
                    ),
                    ensure_ascii=False,
                )
            )
            return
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
