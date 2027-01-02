"""WorkKit dashboard. Loopback only. Local actions are allowlisted."""

import json
import platform
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import uuid
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

from workkit_app.application import (
    flow_handoff,
    flows,
    knowledge,
    learning,
    lifecycle,
    repo_knowledge,
    retrospective,
    skill_profiles,
    synthesis,
    task_editor,
    workspace_data,
)
from workkit_app.application import history as archive
from workkit_app.application import projects as project_names
from workkit_app.application import sessions as wk
from workkit_app.application.records import (
    DRAFTS,
    builtin_flows,
    change_memory,
    check,
    flow_action,
    flow_detail,
    flow_history,
    preference_details,
    search_memories,
    task_detail,
    task_page,
)
from workkit_app.application.records import Drafts as Drafts
from workkit_app.application.records import memory_rev as memory_rev
from workkit_app.diagnostics import report
from workkit_app.infrastructure import desktop
from workkit_app.infrastructure.meter import Meter
from workkit_app.interfaces.http_routes import make_handler
from workkit_app.manifest import WEB_SCRIPTS
from workkit_app.paths import ROOT, WEB, codex_home, dashboard_port

LOCAL_ONLY = not (ROOT / "sync.py").is_file() or "--local" in sys.argv


if not LOCAL_ONLY:
    from workkit_app.application import capabilities as cap
    from workkit_app.application import sync as z
    from workkit_app.infrastructure import upgrade as up


CODEX = codex_home()
METER = Meter(CODEX)
if LOCAL_ONLY:
    METER.started = True  # Do not initialize an optional encoder that may fetch a vocabulary.
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
JOB = {}


def roots():
    return {
        "Codex": CODEX / "skills",
        "Agents": Path.home() / ".agents/skills",
        "系统": CODEX / "skills/.system",
    }


def skills():
    result = {}
    for group, root in roots().items():
        for p in sorted(root.glob("*/SKILL.md")):
            if (
                p.is_symlink()
                or p.parent.is_symlink()
                or not p.resolve().is_relative_to(root.resolve())
            ):
                continue
            key = group + "/" + p.parent.name
            result[key] = p
    cache = CODEX / "plugins" / "cache"
    for p in sorted(cache.glob("*/*/*/skills/*/SKILL.md")):
        if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(cache.resolve()):
            parts = p.relative_to(cache).parts
            result["插件缓存/" + parts[1] + "/" + parts[4] + "@" + parts[2]] = p
    return result


def head(p):
    try:
        with p.open(encoding="utf-8-sig") as f:
            text = f.read(2500)
        m = re.search(r"(?m)^description:\s*[|>]?\s*([^\n]+)", text)
        return m[1].strip(" \"'")[:180] if m else ""
    except (OSError, UnicodeError):
        return ""


def hooks():
    try:
        cfg = json.loads((CODEX / "hooks.json").read_bytes())["hooks"]
        return {
            n: sum(
                "workkit.py" in h.get("command", "").lower()
                for g in cfg.get(n, [])
                for h in g["hooks"]
            )
            for n in ("SessionStart", "UserPromptSubmit", "Stop")
        }
    except Exception:
        return {}


def asset(db, key):
    row = db.execute(
        "select rev,body,conflict,remove_local from library where name=?", (key,)
    ).fetchone()
    if not row:
        return None
    rev, base, conflict, removed = row
    p = cap.location(wk.HOME, key)
    try:
        text = cap.read(p)
    except (ValueError, OSError):
        text = None
    if rev and not base and not text and not conflict and not removed:
        return None
    status = (
        "冲突"
        if conflict
        else "待撤销"
        if removed
        else "检查文件"
        if text is None
        else "待同步"
        if text != base or not rev
        else "已同步"
    )
    return dict(
        key=key,
        body=text or "",
        rev=wk.digest(str((rev, text, conflict, removed))),
        state=status,
        follow=bool(db.execute("select 1 from sources where name=?", (key,)).fetchone()),
        remote=json.loads(conflict)["body"] if conflict else None,
    )


def state(db):
    profiles = skill_profiles.profiles(db)
    cfg = dict(db.execute("select key,value from sync_config"))
    assets = (
        []
        if LOCAL_ONLY
        else [
            a
            for (k,) in db.execute("select name from library order by name")
            if (a := asset(db, k))
        ]
    )
    for item in assets:
        item["intro"] = item.pop("body")[:130]
        item.pop("remote")
    recent = search_memories(db, {}, 3)
    shares = []
    for (name,) in (
        [] if LOCAL_ONLY else db.execute("select distinct name from sync_events order by name")
    ):
        vs = wk.heads(db, name)
        if len(vs) == 1 and vs[0]["kind"] == "取消共享":
            continue
        shares.append(dict(name=name, versions=vs))
    path = ROOT / "updater.json"
    meta = json.loads(path.read_bytes()) if not LOCAL_ONLY and path.exists() else {}
    count, used = db.execute("select count(*),coalesce(sum(used),0) from turns").fetchone()
    starters = [
        dict(key=k, name=v["name"], count=len(v["steps"])) for k, v in builtin_flows().items()
    ]
    active = db.execute("select count(*) from task_index where archived=0").fetchone()[0]
    if LOCAL_ONLY:
        cfg = {"mode": cfg.get("mode", "balanced")}
    sessions, projects = project_names.workspace_index(db, CODEX)
    return dict(
        projects=projects,
        learning=learning.snapshot(db),
        projectInfo=repo_knowledge.overview(db),
        sessions=sessions,
        localOnly=LOCAL_ONLY,
        activeCount=active,
        starters=starters,
        recentTasks=task_page(db, {})["rows"][:3],
        health=None if LOCAL_ONLY else z.latest_health(db),
        runs=flows.overview(db),
        assets=assets,
        memories=recent["rows"],
        memoryTotal=recent["total"],
        distillation=knowledge.summary(db),
        shares=shares,
        stats=METER.refresh(sessions=sessions),
        job=JOB,
        hooks=hooks(),
        skills=[dict(key=k, intro=head(p), **profiles.get(k, {})) for k, p in skills().items()],
        ver=wk.VERSION,
        installed=bool(meta),
        updates=bool(meta and not meta.get("paused")),
        checked=meta.get("checked"),
        rollback=bool(meta.get("backup")),
        repo=cfg.get("vault"),
        last=cfg.get("success"),
        error=cfg.get("error"),
        updateError=cfg.get("update_error"),
        pending=0
        if LOCAL_ONLY
        else db.execute("select count(*) from sync_events where sent=0").fetchone()[0],
        paused=cfg.get("sync_pause") == "1",
        turns=count,
        used=used,
        skipped=db.execute("select coalesce(sum(amount),0) from reductions").fetchone()[0],
        alias=cfg.get("device_alias", platform.system()),
        system=platform.system(),
        register=cfg.get("device_share") == "1",
        devices=json.loads(cfg.get("peer_list", "[]")),
        mode=cfg.get("mode", "balanced"),
    )


def job_worker(op):
    global JOB
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "sync.py"), op],
            capture_output=True,
            timeout=240,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        ok = result.returncode == 0
        result_text = result.stdout.decode(errors="ignore").strip() if op == "update" and ok else ""
        JOB = dict(op=op, ok=ok, done=True, when=int(time.time()), result=result_text[:60])
    except Exception as exc:
        report("worker", exc)
        JOB = dict(op=op, ok=False, done=True, when=int(time.time()))


LOCAL_ACTIONS = {
    "knowledge-evidence",
    "knowledge-change",
    "knowledge-list",
    "repo-list",
    "trace-list",
    "shelf",
    "project-index",
    "project-read",
    "project-turns",
    "project-preview",
    "distill-preview",
    "learning",
    "project-card",
    "session-project",
    "project-label",
    "history-scan",
    "history-preview",
    "history-import",
    "backup-plan",
    "packages",
    "package-diff",
    "flow-insights",
    "flow-search",
    "lessons",
    "promote",
    "task-change",
    "task-create",
    "task-detail",
    "tasks",
    "explain",
    "pref-details",
    "skill-check",
    "skill-profile",
    "bulk-favorite",
    "skill-use",
    "search",
    "state",
    "meter",
    "recount",
    "review-page",
    "review-change",
    "flow-detail",
    "flow-history",
    "flow-handoff",
    "flow-preview",
    "flow-start",
    "flow-action",
    "memory",
    "forget",
}


def action(db, d):
    op = d["op"]
    key = d.get("key", "")
    if LOCAL_ONLY:
        if op == "setting" and key == "mode":
            mode = d.get("body")
            check(isinstance(mode, str) and mode in wk.LIMITS, "未知预算")
            with db:
                db.execute("insert or replace into sync_config values('mode',?)", (mode,))
            return {"ok": True}
        check(
            op in LOCAL_ACTIONS or (op == "detail" and d.get("local") is True),
            "本机模式未启用此操作",
        )
    body = d.get("body", "").strip()
    if op in ("project-index", "project-read", "project-turns", "project-preview"):
        from workkit_app.application import project_reader

        sessions, projects = project_names.workspace_index(db, CODEX)
        if op == "project-index":
            rows = project_reader.catalog(db, projects)
            last = {}
            for item in sessions:
                if item.get("assigned"):
                    s = item["scope"]
                    last[s] = max(last.get(s, 0), item.get("updated") or 0)
            return dict(
                projects=sorted(rows, key=lambda p: -last.get(p["scope"], 0)),
                ver=wk.VERSION,
                job={},
                localOnly=LOCAL_ONLY,
            )
        scope = d.get("scope")
        found = next(
            (p for p in projects if p["scope"] == scope and p.get("kind", "project") == "project"),
            None,
        )
        check(bool(scope and found), "项目不可用，请检查本机项目目录和同步状态")
        if op == "project-preview":
            from workkit_app.application import project_portrait
            from workkit_app.application import sessions as hooks
            from workkit_app.domain.context import render
            from workkit_app.domain.privacy import PRIVATE, SECRET

            check(project_portrait.enabled(db, scope), "该项目已停用")
            check(
                0 < len(body) <= 300
                and "\n" not in body
                and not PRIVATE.search(body)
                and not SECRET.search(body),
                "请使用不含敏感信息的单行问题",
            )
            blocked = bool(
                db.execute(
                    "select 1 from sync_config where key=? and value='1'",
                    ("local.index_failed." + scope,),
                ).fetchone()
            )
            lines = knowledge.lookup(db, scope, "", body, include_files=not blocked)
            return dict(
                context=render(lines, hooks.context_budget(db), None, 1),
                count=len(lines),
                blocked=blocked,
            )
        if op == "project-turns":
            from workkit_app.application import turn_trace

            rows = turn_trace.recent(db, scope)
            for row in rows:
                row.pop("before", None)
            return dict(rows=rows)
        return project_reader.read(db, scope)
    if op == "shelf":
        from workkit_app.application import wiki

        _, projects = project_names.workspace_index(db, CODEX)
        return dict(
            shelves={
                p["scope"]: wiki.shelf(db, p["scope"])
                for p in projects
                if not p.get("kind") or p["kind"] == "project"
            }
        )
    if op == "learning":
        return learning.action(db, CODEX, d)
    if op == "knowledge-evidence":
        check(isinstance(d.get("scope"), str) and isinstance(key, str), "条目无效")
        return dict(text=retrospective.original(db, d["scope"], key, CODEX, wk.project_scope))
    if op == "knowledge-change":
        return lifecycle.change(db, d)
    if op in ("knowledge-list", "repo-list", "trace-list"):
        check(
            isinstance(d.get("scope"), str) and project_names.known_scope(db, CODEX, d["scope"]),
            "项目已变化",
        )
        if op == "trace-list":
            from workkit_app.application import traceability, wiki

            result = traceability.view(db, CODEX, d["scope"])
            result["wiki"] = wiki.pages_for(db, d["scope"]) + wiki.reader_pages(db, d["scope"])
            return result
        if op == "repo-list":
            return repo_knowledge.catalog(db, d["scope"])
        return dict(items=lifecycle.entries(db, d["scope"]), **synthesis.view(db, d["scope"]))
    if op == "distill-preview":
        return knowledge.preview(d.get("sample"), d.get("question"))
    if op == "skill-check":
        path = skills().get(key) if isinstance(key, str) else None
        check(path and path.is_file(), "技能已移除，请刷新")
        return skill_profiles.inspect_environment(path)
    if op == "package-diff":
        from workkit_app.application.packages import preview_changes

        return preview_changes(wk.HOME, key, d.get("old"), d.get("new"))
    if op == "project-card":
        return project_names.update_card(db, CODEX, d)
    if op == "session-project":
        return project_names.assign(db, CODEX, d)
    if op == "project-label":
        return project_names.set_label(db, CODEX, d)
    if op == "history-scan":
        return archive.summaries(CODEX, d.get("keys"))
    if op == "history-preview":
        return archive.review(db, CODEX, key)
    if op == "history-import":
        with db:
            return archive.review(db, CODEX, key, d.get("selected") or [])
    if op == "backup-plan":
        from workkit_app.infrastructure.snapshots import backup_plan

        return backup_plan(wk.HOME)
    if op == "packages":
        from workkit_app.infrastructure.catalog import recent_packages

        return recent_packages(wk.HOME)
    if op == "flow-search":
        return flows.search_runs(db, d.get("query", ""), d.get("state", ""), d.get("page", 1))
    if op == "flow-insights":
        with db:
            db.execute("begin")
            return flows.insights(db, d.get("page", 1))
    if op == "flow-handoff":
        with db:
            db.execute("begin")
            return flow_handoff.preview(db, key, d.get("revision"), wk.context_budget(db))
    if op == "flow-history":
        return flow_history(db, key, d.get("before"))
    if op == "flow-detail":
        return flow_detail(db, key)
    if op == "lessons":
        with db:
            db.execute("begin")
            return workspace_data.lessons(db, wk, d.get("page", 1))
    if op == "review-page":
        with db:
            db.execute("begin")
            return workspace_data.review_page(db, d.get("mode"), d.get("page"))
    if op == "task-create":
        return task_editor.create(db, CODEX, d)
    if op == "task-change":
        return task_editor.change(db, d)
    if op == "task-detail":
        with db:
            db.execute("begin")
            return task_detail(db, d)
    if op == "tasks":
        return task_page(db, d)
    if op == "pref-details":
        with db:
            db.execute("begin")
            return preference_details(db, d)
    if op == "explain":
        scope, mode, query = d.get("scope", "global"), d.get("mode", "balanced"), d.get("query")
        check(
            isinstance(scope, str)
            and (scope == "global" or project_names.known_scope(db, CODEX, scope)),
            "未知项目",
        )
        check(
            isinstance(mode, str) and mode in wk.LIMITS and isinstance(query, str),
            "请输入查询和预算",
        )
        return wk.explain_preferences(db, scope, query, mode)
    if op == "search":
        return search_memories(db, d)
    if op == "state":
        return state(db)
    if op == "detail":
        if d.get("local"):
            path = skills().get(key)
            check(path and path.stat().st_size <= 262144, "文件不存在或超出预览限制")
            return {
                "body": path.read_text(encoding="utf-8-sig"),
                "rev": wk.digest(path.read_bytes().hex()),
            }
        item = asset(db, key)
        check(item)
        return item
    if op == "meter":
        return METER.refresh()
    if op == "recount":
        METER.refresh(rebuild=True)
        return {"ok": True}
    global JOB
    with LOCK:
        check(not JOB or JOB.get("done"), "后台操作执行中，请稍后重试")
        if op == "promote":
            return workspace_data.promote(db, wk, d.get("page"), key)
        if op == "review-change":
            check(
                d.get("operation") in ("fold", "undo")
                and isinstance(key, str)
                and re.fullmatch("[a-f0-9]{64}", key)
                and type(d.get("page")) is int,
                "无效的审阅操作",
            )
            return workspace_data.review(db, d["operation"], key, d["page"])
        if op == "flow-preview":
            return DRAFTS.prepare(db, d)
        if op == "flow-start":
            return DRAFTS.launch(db, key)
        if op == "flow-action":
            return flow_action(db, d)
        if op in ("sync", "update", "rollback", "pause", "resume"):
            check((ROOT / "updater.json").exists(), "请从安装目录启动")
            JOB = dict(op=op, done=False)
            threading.Thread(target=job_worker, args=(op,), daemon=True).start()
            return {"queued": True}
        with db:
            if op == "bulk-favorite":
                skill_profiles.bulk_favorite(db, set(skills()), d)
            elif op in ("skill-profile", "skill-use"):
                check(isinstance(key, str) and key in skills(), "技能已移除，请刷新")
                skill_profiles.record(db, key, d)
            elif op in ("memory", "forget"):
                change_memory(db, d, codex=CODEX)
            elif op == "handoff":
                check(d["kind"] in ("共享偏好", "共享交接", "取消共享"))
                check(re.fullmatch(r"[\w.-]{1,40}", key))
                check(sorted(v["id"] for v in wk.heads(db, key)) == sorted(d.get("ids", [])))
                val = wk.share_action(db, d["kind"] + " " + key + ("：" + body if body else ""))
                check("已登记" in val, val)
            elif op == "save":
                cap.valid(body)
                path = cap.location(wk.HOME, key)
                old = asset(db, key)
                check((old["rev"] if old else None) == d.get("rev"))
                check(old or not path.exists(), "同名文件已存在")
                check(
                    not old
                    or (old["state"] not in ("冲突", "检查文件", "待撤销") and not old["follow"]),
                    "请先处理冲突或解除来源跟踪",
                )
                if old:
                    cap.backup(wk.HOME, key, old["body"])
                cap.write(path, body)
                db.execute("insert or ignore into library(name) values(?)", (key,))
            elif op == "edit_skill":
                path = skills().get(key)
                check(path and key.startswith("Codex/"), "仅允许编辑用户自建 Codex 技能")
                check(wk.digest(path.read_bytes().hex()) == d["rev"])
                check(
                    body.startswith("---")
                    and re.search(r"(?m)^name:", body)
                    and re.search(r"(?m)^description:", body),
                    "请保留合法的 SKILL.md 头部",
                )
                check(len(body.encode()) <= 262144, "文件过大")
                original = path.read_bytes()
                folder = wk.HOME / "backups" / "skills"
                folder.mkdir(parents=True, exist_ok=True)
                (folder / (path.parent.name + "-" + uuid.uuid4().hex + ".md")).write_bytes(original)
                up.atomic(path, (body + "\n").encode())
            elif op == "import":
                path = skills().get(d["source"])
                check(
                    path
                    and d["source"].startswith(("Codex/", "Agents/"))
                    and key.startswith("skill/")
                )
                check(wk.digest(path.read_bytes().hex()) == d["rev"])
                check(not asset(db, key), "能力名已占用")
                cap.command(
                    db,
                    ["share", key, str(path)] + (["--follow"] if d.get("follow") else []),
                    wk.HOME,
                )
            elif op in ("unshare", "detach", "resolve"):
                old = asset(db, key)
                check(old and old["rev"] == d["rev"])
                side = d.get("side", "local")
                check(side in ("local", "remote"))
                cap.command(db, [op, key, side], wk.HOME)
            elif op == "setting":
                if key == "device_alias":
                    check(
                        re.fullmatch(r"[\w .-]{1,32}", body),
                        "名称仅允许 1–32 个文字、数字、空格、点、横线",
                    )
                elif key == "mode":
                    check(body in wk.LIMITS)
                elif key in ("device_share", "sync_pause"):
                    check(body in ("0", "1"))
                else:
                    raise ValueError("不支持此配置")
                if key == "device_share" and not z.cfg(db, "device_id"):
                    z.setcfg(db, "device_id", uuid.uuid4().hex)
                z.setcfg(db, key, body)
            else:
                raise ValueError("未知操作")
    return {"ok": True}


def render_page() -> bytes:
    page = (WEB / "index.html").read_bytes()
    return (
        page.replace(b"/*WORKKIT_CSS*/", (WEB / "styles.css").read_bytes())
        .replace(
            b"/*WORKKIT_JS*/", b"\n;\n".join((WEB / name).read_bytes() for name in WEB_SCRIPTS)
        )
        .replace(b"__TOKEN__", TOKEN.encode())
    )


def dispatch(request):
    with closing(wk.open_db()) as db:
        return action(db, request)


class DashboardServer(ThreadingHTTPServer):
    allow_reuse_port = False

    def server_bind(self):
        if sys.platform == "win32":
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # Only serve the numeric loopback address. HTTPServer normally does a
        # blocking reverse DNS lookup here, which may hang during login/offline.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def server(port):
    with closing(wk.open_db()) as db:
        if not LOCAL_ONLY:
            cap.setup(db)
        flows.setup(db)
    http = DashboardServer(
        ("127.0.0.1", port), make_handler(TOKEN, LOCAL_ONLY, render_page, dispatch)
    )
    http.authority = "127.0.0.1:" + str(http.server_port)
    return http


def main():
    port = dashboard_port()
    epoch = desktop.generation()
    try:
        app = server(port)
    except OSError as exc:
        import errno

        if "--managed" in sys.argv and exc.errno in (errno.EADDRINUSE, 10048, 10013):
            raise SystemExit(desktop.BUSY) from None
        raise
    with app:
        mark = desktop.marker(app.server_port)
        mark.parent.mkdir(parents=True, exist_ok=True)
        app.instance = secrets.token_hex(24).encode()
        mark.write_bytes(app.instance)
        version_file = ROOT / "workkit_app" / "__init__.py"
        stamp = version_file.stat().st_mtime_ns
        if "--managed" in sys.argv:

            def monitor():
                while (
                    desktop.generation() == epoch
                    and version_file.exists()
                    and version_file.stat().st_mtime_ns == stamp
                ):
                    time.sleep(1)
                app.shutdown()

            threading.Thread(target=monitor, daemon=True).start()
        METER.refresh()
        app.serve_forever()
        if "--managed" in sys.argv and desktop.generation() == epoch:
            raise SystemExit(desktop.RELOAD)
