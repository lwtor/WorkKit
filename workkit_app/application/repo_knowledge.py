"""Incremental, project-bound evidence from Git commits."""

import json
import subprocess
import time
from sqlite3 import Connection
from typing import Any

from workkit_app.domain.identity import digest
from workkit_app.domain.recall import query_terms, terms
from workkit_app.infrastructure.repository_identity import repository_key, root_for
from workkit_app.infrastructure.repository_scan import git, scan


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
        if row and row[0] == rev:
            return dict(revision=rev[:10], changed=0)
        old = dict(
            db.execute("select path,blob from repo_files where scope=? and repo=?", (scope, repo))
        )
        blobs, changes, commits = scan(root, rev, old)
        removed = old.keys() - blobs.keys()
        with db:
            db.execute("begin immediate")
            if (
                db.execute(
                    "select revision from repo_heads where scope=? and repo=?", (scope, repo)
                ).fetchone()
                != row
            ):
                return dict(skipped="其他会话已更新")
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
        return dict(revision=rev[:10], files=len(blobs), changed=len(changes), removed=len(removed))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return dict(error=type(exc).__name__)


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
    }
    results = []
    for path, kind, summary, rev in db.execute(
        """select f.path,f.kind,f.summary,h.revision from repo_files f join repo_heads h using(scope,repo)
       where f.scope=? and f.summary!='' order by f.path limit 4000""",
        (scope,),
    ):
        common = terms_in & terms(path + " " + summary)
        score = len(common) + sum(3 for t in common if t in path.lower())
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
        dict(name=name, revision=revision[:8], commits=json.loads(commits))
        for name, revision, commits in db.execute(
            "select name,revision,commits from repo_heads where scope=?", (scope,)
        )
    ]
    files = [
        dict(path=path, kind=kind, summary=summary)
        for path, kind, summary in db.execute(
            "select path,kind,summary from repo_files where scope=? order by path limit 4000",
            (scope,),
        )
    ]
    return dict(heads=heads, files=files)
