"""Project mapping, preference review and read-only host queries."""

import hashlib
import html
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def duplicate_groups(db, limit=50, offset=0):
    """Group once and fetch candidate ids by primary key instead of rescanning events."""
    db.create_function("compact", 1, lambda body: " ".join(body.split()))
    sql = """select scope,group_concat(id)
             from events where kind='pref' and id not in (select hidden from inactive_prefs)
             and id not in (select kept from folds)
             group by scope,compact(body) having count(*)>1
             order by max(id) desc limit ? offset ?"""
    groups = []
    for scope, raw_ids in db.execute(sql, (limit, offset)):
        ids = sorted(map(int, raw_ids.split(",")), reverse=True)
        records = []
        for first in range(0, len(ids), 500):
            batch = ids[first : first + 500]
            placeholders = ",".join("?" for _ in batch)
            records.extend(
                dict(id=i, body=b)
                for i, b in db.execute(
                    "select id,body from events where id in ("
                    + placeholders
                    + ") and scope=? and kind='pref' order by id desc",
                    [*batch, scope],
                )
            )
        if len(records) != len(ids) or len({" ".join(r["body"].split()) for r in records}) != 1:
            continue
        token = hashlib.sha256(json.dumps([scope, records]).encode()).hexdigest()
        groups.append(dict(scope=scope, keep=records[0]["id"], records=records, token=token))
    return groups


def review_page(db, mode, page):
    if mode not in ("candidates", "folded") or type(page) is not int or not 1 <= page <= 10000:
        raise ValueError("Invalid review page")
    offset = (page - 1) * 8
    if mode == "candidates":
        groups = duplicate_groups(db, 9, offset)
    else:
        groups = []
        for token, keep, scope, body, n in db.execute(
            """
            select f.token,f.kept,e.scope,e.body,count(*) from folds f
            join events e on f.kept=e.id group by f.token,f.kept
            order by f.kept desc limit 9 offset ?""",
            (offset,),
        ):
            groups.append(
                dict(
                    scope=scope,
                    keep=keep,
                    records=[dict(id=keep, body=body)],
                    token=token,
                    hidden=n,
                )
            )
    for group in groups:
        group["scope"] = "全局" if group["scope"] == "global" else group["scope"][:8]
        group["count"] = len(group["records"])
        if group["count"] > 12 or any(len(r["body"]) > 4000 for r in group["records"]):
            group["records"] = []
            group["token"] = None
    return dict(groups=groups[:8], more=len(groups) > 8, page=page, mode=mode)


def review(db, action, token, page=None):
    if action == "review":
        return duplicate_groups(db)
    if action == "folded":
        return [
            dict(hidden=h, kept=k, token=t)
            for h, k, t in db.execute("select hidden,kept,token from folds order by kept desc")
        ]
    with db:
        db.execute("begin immediate")
        if action == "undo":
            changed = db.execute("delete from folds where token=?", (token,)).rowcount
            if not changed:
                raise ValueError("No matching fold")
            return dict(restored=changed)
        if action != "fold":
            raise ValueError("Unknown operation")
        candidates = (
            duplicate_groups(db) if page is None else review_page(db, "candidates", page)["groups"]
        )
        for group in candidates:
            if token and group["token"] == token:
                keep = group["keep"]
                db.executemany(
                    "insert into folds values(?,?,?)",
                    [(entry["id"], keep, token) for entry in group["records"][1:]],
                )
                return dict(kept=keep, token=token)
        raise ValueError("Group changed or missing, review again")


def project_commands(commands):
    project = commands.add_parser("project").add_subparsers(dest="operation", required=True)
    project.add_parser("list")
    project.add_parser("index").add_argument("directory", type=Path)
    for op in ("archive", "restore"):
        project.add_parser(op).add_argument("alias")
    for op in ("exclude", "include"):
        project.add_parser(op).add_argument("directory", type=Path)
    for action in ("create", "preview", "link", "unlink"):
        cmd = project.add_parser(action)
        cmd.add_argument("alias")
        cmd.add_argument("directory", type=Path)
        if action == "link":
            cmd.add_argument("token")


def project_action(db, args, wk):
    if args.operation == "index":
        from workkit_app.application import repo_knowledge, wiki

        scope = wk.project_scope(db, args.directory)
        result = repo_knowledge.refresh(db, scope, str(args.directory), explicit=True)
        # The CLI has no Stop hook to publish the new reader revision.
        # Also repair an older installation when HEAD is unchanged.
        if result.get("revision"):
            with db:
                db.execute("begin immediate")
                wiki.update_local(db, scope)
        return result
    if args.operation == "list":
        return [
            dict(alias=a, scope=w, linked=n)
            for a, w, n in db.execute(
                """select p.alias,p.scope,count(l.directory) from projects p
            left join project_links l on p.scope=l.scope group by p.alias order by p.alias"""
            )
        ]
    if args.operation in ("exclude", "include", "archive", "restore"):
        with db:
            if args.operation in ("archive", "restore"):
                result = db.execute(
                    "select scope from projects where alias=?", (args.alias,)
                ).fetchone()
                if not result:
                    raise ValueError("Unknown project")
                key = "local.archived." + result[0]
            else:
                key = "local.exclude." + wk.directory_id(args.directory)
            if args.operation in ("exclude", "archive"):
                db.execute("insert or replace into sync_config values(?, '1')", (key,))
            else:
                db.execute("delete from sync_config where key=?", (key,))
        return dict(operation=args.operation, updated=True)
    alias = args.alias
    if not re.fullmatch(r"[a-z0-9一-龥_-]{1,40}", alias):
        raise ValueError("Use a short lowercase project alias")
    if not args.directory.is_dir():
        raise ValueError("Directory missing")
    path = wk.directory_id(args.directory)
    with db:
        db.execute("begin immediate")
        row = db.execute("select scope from projects where alias=?", (alias,)).fetchone()
        existing = db.execute(
            "select scope from project_links where directory=?", (path,)
        ).fetchone()
        owner = db.execute("select alias from projects where scope=?", (path,)).fetchone()
        if args.operation == "create":
            if row or owner or existing:
                raise ValueError("Alias or directory already in use")
            db.execute("insert into projects values(?,?)", (alias, path))
            return dict(alias=alias, scope=path)
        if not row:
            raise ValueError("Unknown project")
        target = row[0]
        if args.operation == "unlink":
            if existing != row:
                raise ValueError("No matching link")
            db.execute("delete from project_links where directory=?", (path,))
            return dict(restored=path)
        if owner or existing:
            raise ValueError("Already a project root or linked directory")

        def summary(w):
            n, latest = db.execute(
                "select count(*),max(id) from events where scope=?", (w,)
            ).fetchone()
            tasks = db.execute("select count(*) from tasks where scope=?", (w,)).fetchone()[0]
            return dict(scope=w, records=n, latest=latest, tasks=tasks)

        plan = dict(
            alias=alias,
            original=summary(path),
            effective=summary(target),
            network=False,
            mode="redirect without moving records",
        )
        token = wk.digest(json.dumps(plan, sort_keys=True))
        if args.operation == "preview":
            return dict(plan, token=token)
        if args.operation != "link" or args.token != token:
            raise ValueError("Expected current preview token")
        db.execute("insert into project_links values(?,?)", (path, target))
        return dict(linked=path, scope=target)


def read_context(db, scope, request):
    """Host adapters only pass a query. Scope is pinned by the launcher."""
    if not isinstance(request, dict) or set(request) - {"op", "query", "page"}:
        raise ValueError("Invalid request fields")
    op = request.get("op")
    text = request.get("query", "")
    page = request.get("page", 1)
    if (
        type(page) is not int
        or not 1 <= page <= 100000
        or not isinstance(text, str)
        or len(text) > 120
    ):
        raise ValueError("Invalid query or page")
    offset = (page - 1) * 10
    if op == "tasks":
        rows = [
            dict(id=t[:12], name=n)
            for t, n in db.execute(
                """select task,coalesce(title,'未命名') from task_index
            where scope=? and archived=0 and instr(lower(coalesce(title,'未命名')),lower(?))
            order by updated desc,task limit 11 offset ?""",
                (scope, text, offset),
            )
        ]
    elif op == "preferences":
        if not text.strip():
            raise ValueError("Preference search needs a term")
        rows = [
            dict(id=i, text=b[:600], truncated=len(b) > 600)
            for i, b in db.execute(
                """select id,body from events where scope=? and kind='pref'
            and id not in (select hidden from inactive_prefs) and instr(lower(body),lower(?))
            order by id desc limit 11 offset ?""",
                (scope, text, offset),
            )
        ]
    elif op == "checkpoint":
        if not re.fullmatch("[0-9a-f]{12}", text):
            raise ValueError("Expected a 12-character task id")
        ids = db.execute(
            """select task from task_index where scope=? and archived=0
            and task like ? limit 2""",
            (scope, text + "%"),
        ).fetchall()
        if len(ids) != 1:
            raise ValueError("Unknown or ambiguous task")
        rows = [
            dict(id=i, kind=k, text=b[:600], truncated=len(b) > 600)
            for i, k, b in db.execute(
                """select id,kind,body from ordered_notes where scope=? and sid=?
            and kind in ('下一步','进度','约束','决策','待办') order by activity desc,id desc limit 11 offset ?""",
                (scope, ids[0][0], offset),
            )
        ]
    else:
        raise ValueError("Unknown operation")
    return dict(protocol=1, page=page, more=len(rows) > 10, items=rows[:10])


def scoped_read(db, directory, scope, request, wk):
    with db:
        db.execute("begin")
        if not directory.is_dir() or wk.project_scope(db, directory) != scope:
            raise ValueError("Project mapping changed. Restart WorkKit.")
        return read_context(db, scope, request)


def serve_reader(db, directory, scope, source, output, wk):
    while True:
        line = source.readline(4097)
        if not line:
            return
        try:
            if len(line) > 4096:
                while line and not line.endswith(b"\n"):
                    line = source.readline(4097)
                raise ValueError("Line too long")
            result = scoped_read(db, directory, scope, json.loads(line.decode("utf8")), wk)
        except (ValueError, RecursionError):
            result = dict(protocol=1, error="invalid_request")
        print(json.dumps(result), file=output, flush=True)


def handoff(db, scope, key, wk, output=None, expected=None):
    if not re.fullmatch("[a-f0-9]{12}", key):
        raise ValueError("Expected 12-character task id")
    with db:
        db.execute("begin")
        rows = db.execute(
            """select task from task_index where scope=? and archived=0
                        and task like ? limit 2""",
            (scope, key + "%"),
        ).fetchall()
        if len(rows) != 1:
            raise ValueError("Unknown or ambiguous active task")
        from workkit_app.application.tasks import task_lines

        notes = list(task_lines(db, scope, rows[0][0]))
    if not notes:
        raise ValueError("No notes for handoff")
    if any(wk.PRIVATE.search(line) or wk.SECRET.search(line) for line in notes):
        raise ValueError("Potentially private record. Review locally before handoff.")
    body = (
        f"# WorkKit · {key}\n\n"
        + "\n\n".join("<pre>" + html.escape(line) + "</pre>" for line in notes)
        + "\n"
    )
    token = wk.digest(body)
    if output is None:
        return dict(preview=body, token=token, records=len(notes))
    if token != expected or output.suffix.lower() != ".md":
        raise ValueError("Expected a new .md file and matching preview token")
    with open(
        output,
        "x",
        encoding="utf8",
        newline="\n",
        opener=lambda name, flags: os.open(name, flags, 0o600),
    ) as stream:
        stream.write(body)
    return dict(exported=True, records=len(notes), token=token)


def reader(args, wk):
    if not args.directory.is_dir():
        raise ValueError("Project directory missing")
    path = wk.HOME / "state.sqlite"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        scope = wk.project_scope(db, args.directory)
        if args.command == "handoff":
            result = handoff(db, scope, args.id, wk, args.output, args.token)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return
        if args.command == "explain":
            report = wk.explain_preferences(db, scope, args.text, args.mode)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return
        if args.command == "serve":
            serve_reader(db, args.directory, scope, sys.stdin.buffer, sys.stdout, wk)
        else:
            request = dict(op=args.op, query=args.query, page=args.page)
            print(
                json.dumps(
                    scoped_read(db, args.directory, scope, request, wk),
                    ensure_ascii=False,
                    indent=2,
                )
            )


def lessons(db, wk, page=1):
    """Candidate evidence comes only from literal repetitions across distinct tasks."""
    if type(page) is not int or not 1 <= page <= 100000:
        raise ValueError("无效页码")

    def safe(body):
        return (
            4 <= len(body) <= 300
            and bool(wk.keys(body))
            and not wk.PRIVATE.search(body)
            and not wk.SECRET.search(body)
            and not re.search(r"不要保存|不要记录|[A-Za-z]:[\\/]|/(Users|home)/", body)
        )

    db.create_function("lesson_ok", 1, safe)
    sql = """select e.scope,e.body,count(distinct e.sid),coalesce(p.alias,substr(e.scope,1,8))
           from events e join tasks t on t.scope=e.scope and t.task=e.sid
           left join projects p on p.scope=e.scope
           where e.kind in ('约束','决策') and e.scope!='global' and lesson_ok(e.body)
             and not exists (select 1 from events x where x.scope=e.scope and x.sid='policy'
                             and x.kind='pref' and x.body=e.body)
           group by e.scope,e.body having count(distinct e.sid)>=2
           order by max(e.id) desc limit 9 offset ?"""
    groups = []
    for scope, body, count, label in db.execute(sql, ((page - 1) * 8,)):
        evidence = [
            dict(id=i, task=s[:12], kind=k)
            for i, s, k in db.execute(
                """select e.id,e.sid,e.kind from events e join tasks t
               on e.scope=t.scope and e.sid=t.task
               where e.scope=? and e.body=? and e.kind in ('约束','决策') order by e.id desc""",
                (scope, body),
            )
        ]
        token = wk.digest(json.dumps([scope, body, evidence]))
        groups.append(
            dict(scope=scope, project=label, body=body, count=count, sources=evidence, token=token)
        )
    return dict(groups=groups[:8], page=page, more=len(groups) > 8, mode="lessons")


def promote(db, wk, page, token):
    with db:
        db.execute("begin immediate")
        for item in lessons(db, wk, page)["groups"]:
            if item["token"] != token:
                continue
            scope = item["scope"]
            wk.save(db, scope, "policy", "pref", item["body"])
            pref = db.execute(
                """select id from events where scope=? and sid='policy'
                and kind='pref' and body=?""",
                (scope, item["body"]),
            ).fetchone()[0]
            db.executemany(
                "insert into pref_sources values(?,?)", [(pref, r["id"]) for r in item["sources"]]
            )
            return dict(id=pref)
        raise ValueError("候选来源已变动，请重新审阅")
