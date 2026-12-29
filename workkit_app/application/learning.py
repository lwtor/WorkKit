"""Local automatic consolidation. Only explicit user actions or opted-in scopes can run Codex."""

import json
import subprocess
import threading
import time
from contextlib import closing
from datetime import date

from workkit_app.application import project_portrait, projects
from workkit_app.application import sessions as wk
from workkit_app.infrastructure import codex_summary as adapter
from workkit_app.infrastructure.learning_input import clean, collect, recalled
from workkit_app.infrastructure.transcripts import discover, short_lines

DEFAULT = dict(model="", budget=30000, enabled=False, allow=[], minutes=30)
FIELDS = ("project", "category", "summary", "knowledge", "preference", "next", "related")


def setup(db):
    db.execute(
        "create table if not exists learn_retry(id text primary key,attempts integer,due integer)"
    )
    db.execute(
        "create table if not exists learn_cursor(k text primary key,n integer,stamp integer,signature text)"
    )
    db.execute(
        """create table if not exists learn_queue(id text primary key,k text,scope text,name text,at integer,items text,state text,result text,children integer,peer integer)"""
    )
    db.execute(
        """create table if not exists learn_usage(id integer primary key,day text,model text,created integer,inputs integer,cached integer,outputs integer,batch integer,status text)"""
    )
    db.execute("create table if not exists learn_settings(k text primary key,v text)")


def read(db, k, default=None):
    row = db.execute("select v from learn_settings where k=?", (k,)).fetchone()
    return json.loads(row[0]) if row else default


def write(db, k, v):
    db.execute(
        "insert or replace into learn_settings values(?,?)", (k, json.dumps(v, ensure_ascii=False))
    )


def options(db):
    return {**DEFAULT, **read(db, "config", {})}


def automatic_allowed(db, cfg, scope):
    return bool(cfg["enabled"] and scope in cfg["allow"] and project_portrait.enabled(db, scope))


def configure(db, d):
    cfg = options(db)
    model = d.get("model", "")
    if model and model not in adapter.models():
        raise ValueError("模型不在本机 Codex 列表")
    if type(d.get("budget")) is not int or not 0 <= d["budget"] <= 300000:
        raise ValueError("额度无效")
    allow = d.get("allow", [])
    if not isinstance(allow, list) or any(not isinstance(x, str) or len(x) != 64 for x in allow):
        raise ValueError("范围无效")
    cfg["trace"] = d.get("trace", cfg.get("trace", False)) is True
    cfg["bootstrap"] = d.get("bootstrap") is True
    cfg["chapters"] = d.get("chapters") is True
    cfg["portraits"] = d.get("portraits") is True
    cfg.update(model=model, budget=d["budget"], enabled=d.get("enabled") is True, allow=allow)
    with db:
        write(db, "config", cfg)


def today(db):
    return db.execute(
        "select coalesce(sum(inputs+outputs),0) from learn_usage where day=?",
        (date.today().isoformat(),),
    ).fetchone()[0]


def snapshot(db):
    setup(db)
    retries = {i: (n, t) for i, n, t in db.execute("select id,attempts,due from learn_retry")}
    jobs = [
        dict(
            id=i,
            key=k,
            scope=s,
            name=n,
            at=t,
            state=st,
            result=json.loads(v),
            children=c,
            peer=h,
            retry=retries.get(i),
        )
        for i, k, s, n, t, st, v, c, h in db.execute(
            "select id,k,scope,name,at,state,result,children,peer from learn_queue order by at desc limit 100"
        )
    ]
    runs = [
        dict(model=m, created=t, inputs=a, cached=b, outputs=c, batch=n, status=st)
        for m, t, a, b, c, n, st in db.execute(
            "select model,created,inputs,cached,outputs,batch,status from learn_usage order by id desc limit 20"
        )
    ]
    return dict(
        config=options(db),
        models=adapter.models(),
        jobs=jobs,
        runs=runs,
        spent=today(db),
        busy=read(db, "lease", 0) > time.time(),
        last=read(db, "last", ""),
        scan=read(db, "scan", {}),
    )


def scan(db, home, history=False, limit=100):
    setup(db)
    cfg = options(db)
    now = int(time.time())
    sessions, ps = projects.workspace_index(db, home)
    bykey = {r["key"]: r for r in sessions}
    names = {p["scope"]: p["name"] for p in ps}
    roots = []
    child = {}
    parts = {}
    for meta, file, cwd in discover(home):
        k = meta["key"]
        if k not in bykey:
            continue
        try:
            head = json.loads(next(short_lines(file)))["payload"]
            parent = head.get("parent_thread_id")
            sid = head.get("id") or head.get("session_id") or k
            if parent:
                child[parent] = child.get(parent, 0) + 1
                parts.setdefault(parent, []).append((file, bykey[k]["scope"]))
                continue
            roots.append((k, file, sid))
        except (OSError, KeyError, ValueError, StopIteration):
            continue
    count = skipped = peers = 0
    for k, file, sid in roots[:limit]:
        row = bykey[k]
        scope = row["scope"]
        if not history and (not row["assigned"] or not automatic_allowed(db, cfg, scope)):
            continue
        stat = file.stat()
        sig = str(stat.st_ino)
        prev = db.execute("select n,stamp,signature from learn_cursor where k=?", (k,)).fetchone()
        if prev and prev[1] == stat.st_mtime_ns and prev[2] == sig:
            continue
        start = prev[0] if prev and prev[2] == sig and stat.st_size > prev[0] else 0
        offset, turns, h, items = collect(file, start)
        if items and (answer := recalled(sid)):
            items.insert(1, [wk.digest(answer)[:12], "历史参考", answer[:115]])
            h += 1
        for sub, subscope in parts.get(sid, []):
            if subscope != scope or (prev and sub.stat().st_mtime_ns <= prev[1]):
                continue
            notes = [x for x in collect(sub)[3] if x[1] == "已提炼"]
            if notes:
                items.append(notes[0])
        peers += h
        if (
            not history
            and now - stat.st_mtime < cfg["minutes"] * 60
            and turns < 15
            and sum(len(v[2]) for v in items) < 2500
        ):
            continue
        prior = {
            x[0]
            for (v,) in db.execute("select items from learn_queue where k=?", (k,))
            for x in json.loads(v)
        }
        items = list({i[0]: i for i in items if i[0] not in prior}.values())
        if all(i[1] == "历史参考" for i in items):
            items = []
        with db:
            if items:
                uid = wk.digest(k + ":" + ":".join(x[0] for x in items))[:20]
                name = names.get(scope, "") if row["assigned"] else ""
                inserted = db.execute(
                    "insert or ignore into learn_queue values(?,?,?,?,?,?,?,?,?,?)",
                    (
                        uid,
                        k,
                        scope,
                        name,
                        int(stat.st_mtime),
                        json.dumps(items, ensure_ascii=False),
                        "pending",
                        "{}",
                        child.get(sid, 0),
                        h,
                    ),
                )
                count += inserted.rowcount
            else:
                skipped += 1
            db.execute(
                "insert or replace into learn_cursor values(?,?,?,?)",
                (k, offset, stat.st_mtime_ns if offset >= stat.st_size else 0, sig),
            )
    report = dict(
        main=min(limit, len(roots)),
        children=sum(child.values()),
        queued=count,
        skipped=skipped,
        peer=peers,
    )
    with db:
        write(db, "scan", report)
    return report


def clean_result(data, source):
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("source"), str)
        or data.get("source") not in {i[0] for i in source}
    ):
        return None
    obj = {k: clean(data.get(k, ""))[:100] for k in FIELDS}
    if not obj["summary"]:
        return None
    obj["source"] = data["source"]
    if not any(i[1] == "用户" for i in source):
        obj["preference"] = ""
    return obj


def reconcile(db, home):
    rows = db.execute(
        "select id,k,scope,name,state,result from learn_queue where state in ('local','pending','failed','review')"
    ).fetchall()
    if not rows:
        return
    sessions, projects_list = projects.workspace_index(db, home)
    index = {s["key"]: s for s in sessions if s["assigned"]}
    names = {p["scope"]: p["name"] for p in projects_list}
    with db:
        for uid, k, old, name, state, result in rows:
            current = index.get(k)
            scope = current["scope"] if current else old
            label = names.get(scope, "") if current else ""
            if (scope, label) == (old, name):
                continue
            if state in ("local", "review"):
                # Reuse only when the old conclusion independently agrees with the new assignment.
                state = (
                    "review"
                    if label
                    and json.loads(result).get("project", "").casefold() == label.casefold()
                    else "local"
                )
            db.execute(
                "update learn_queue set scope=?,name=?,state=? where id=? and state not in ('accepted','dismissed','running')",
                (scope, label, state, uid),
            )


def schedule_retry(db, uid):
    row = db.execute("select attempts from learn_retry where id=?", (uid,)).fetchone()
    n = row[0] if row else 0
    delays = (300, 1800, 7200)
    due = int(time.time()) + delays[n] if n < len(delays) else 0
    db.execute("insert or replace into learn_retry values(?,?,?)", (uid, n + 1, due))


SESSION_WAIT = "预计超出今日预算，已保留队列"


def execute(db, manual=False):
    cfg = options(db)
    if not manual and not cfg["enabled"]:
        return
    if not manual:
        with db:
            for scope in cfg["allow"]:
                if not automatic_allowed(db, cfg, scope):
                    continue
                db.execute(
                    """update learn_queue set state='pending' where state='failed' and scope=? and name!=''
                    and id in (select id from learn_retry where due between 1 and ?)""",
                    (scope, int(time.time())),
                )
    batch = {}
    evidence = {}
    group = None
    for uid, s, name, raw, num in db.execute(
        "select id,scope,name,items,children from learn_queue where state='pending' order by at desc"
    ):
        if batch and (group != s or not name or not next(iter(batch.values()))["hint"]):
            continue
        if not manual and (not name or not automatic_allowed(db, cfg, s)):
            continue
        group = s
        items = json.loads(raw)
        chosen = items[:4]
        if len(items) > 4:
            chosen.append(items[-1])
        evidence[uid] = chosen
        hints = [
            json.loads(r[0])
            for r in db.execute(
                "select v from learn_settings where k glob 'feedback.*' order by rowid desc limit 30"
            )
        ]
        previous = [
            r["fields"].get("category", "")
            for r in hints
            if r["scope"] == s and r["fields"].get("category")
        ][:2]
        batch[uid] = dict(id=uid, hint=name, previous=previous, children=num, evidence=chosen)
        if len(batch) >= 10:
            break
    if not batch:
        return
    model = cfg["model"]
    predicted = 13500 + len(json.dumps(batch, ensure_ascii=False).encode()) + len(batch) * 400
    while len(batch) > 1 and today(db) + predicted > cfg["budget"]:
        batch.popitem()
        predicted = 13500 + len(json.dumps(batch, ensure_ascii=False).encode()) + len(batch) * 400
    if today(db) + predicted > cfg["budget"]:
        return SESSION_WAIT
    with db:
        db.execute("begin immediate")
        latest = options(db)
        if not manual and not automatic_allowed(db, latest, group):
            return
        if today(db) + predicted > latest["budget"]:
            return SESSION_WAIT
        if latest["model"] != model:
            return
        if any(
            not db.execute(
                "select 1 from learn_queue where id=? and state='pending' and scope=? and name=?",
                (uid, group, item["hint"]),
            ).fetchone()
            for uid, item in batch.items()
        ):
            return
        db.executemany("update learn_queue set state='running' where id=?", [(x,) for x in batch])
    try:
        result, usage, err = adapter.run(list(batch.values()), model)
    except (subprocess.TimeoutExpired, OSError):
        result, usage, err = [], {}, "Codex 调用失败"
    accepted = {}
    if isinstance(result, list):
        for item in result:
            if not isinstance(item, dict):
                continue
            uid = item.get("id")
            if isinstance(uid, str) and uid in batch and (obj := clean_result(item, evidence[uid])):
                accepted[uid] = obj
    if len(accepted) != len(batch) and not err:
        err = "部分结果未通过证据校验"
    with db:
        db.execute("begin immediate")
        revoked = not manual and not automatic_allowed(db, options(db), group)
        if revoked:
            accepted.clear()
            err = "后台授权已变化，结果未保存"
        if not manual:
            write(db, "overview_next", True)
        db.execute(
            "insert into learn_usage(day,model,created,inputs,cached,outputs,batch,status) values(?,?,?,?,?,?,?,?)",
            (
                date.today().isoformat(),
                model or "Codex 默认",
                int(time.time()),
                usage.get("input_tokens", 0),
                usage.get("cached_input_tokens", 0),
                usage.get("output_tokens", 0),
                len(batch),
                err or "完成",
            ),
        )
        for uid in batch:
            if revoked:
                db.execute(
                    "update learn_queue set state='pending' where id=? and state='running'", (uid,)
                )
                continue
            obj = accepted.get(uid)
            if not obj and err in ("Codex 调用失败", "Codex 未返回用量"):
                schedule_retry(db, uid)
            else:
                db.execute("delete from learn_retry where id=?", (uid,))
            db.execute(
                "update learn_queue set state=?,result=? where id=?",
                ("review" if obj else "failed", json.dumps(obj or {}, ensure_ascii=False), uid),
            )
    return err or f"已整理 {len(accepted)} 条"


def auto_merge(db, home):
    jobs = db.execute(
        "select id,k,scope,name,result,items,at from learn_queue where state='review' order by at desc"
    ).fetchall()
    if not jobs:
        return 0
    sessions, ps = projects.workspace_index(db, home)
    assigned = {r["key"]: r["scope"] for r in sessions if r["assigned"]}
    names = {p["scope"]: p["name"] for p in ps}
    count = 0
    for uid, k, scope, name, body, items, at in jobs:
        obj = json.loads(body)
        evidence = json.loads(items)
        source = next((x for x in evidence if x[0] == obj.get("source")), None)
        if (
            name
            and project_portrait.enabled(db, scope)
            and assigned.get(k) == scope
            and names.get(scope) == name
            and obj.get("project", "").casefold() == name.casefold()
            and source
            and source[1] in ("用户", "已提炼")
        ):
            fields = {key: obj[key] for key in ("summary", "category", "knowledge") if obj.get(key)}
            pref = obj.get("preference")
            if pref and any(
                role == "用户"
                and pref.rstrip("。") in text
                and any(t in text for t in ("以后", "默认", "每次", "始终", "优先"))
                for _, role, text in evidence
            ):
                fields["preference"] = pref
            try:
                decide(
                    db,
                    home,
                    dict(id=uid, choice="accept", scope=scope, fields=fields),
                    index=(sessions, ps),
                    stamp=at,
                )
                count += 1
                continue
            except ValueError:
                pass
        with db:
            db.execute("update learn_queue set state='local' where id=? and state='review'", (uid,))
    return count


OVERVIEW_WAIT = "项目概览等待可用预算"


def generate_overview(db):
    from workkit_app.application import project_portrait as portrait

    cfg = options(db)
    if not cfg["enabled"] or not cfg.get("portraits"):
        return None
    for scope in sorted(cfg["allow"], key=lambda s: read(db, "portrait.attempt." + s, 0)):
        if (
            portrait.read(db, scope)
            or db.execute(
                "select 1 from repo_files where scope=? and kind='项目概览'", (scope,)
            ).fetchone()
        ):
            continue
        if not portrait.enabled(db, scope):
            continue
        key = "portrait.attempt." + scope
        now = int(time.time())
        if now - read(db, key, 0) < 86400:
            continue
        if today(db) + 27000 > cfg["budget"]:
            return OVERVIEW_WAIT
        sid = "worker." + scope
        with db:
            db.execute("begin immediate")
            latest = options(db)
            if not automatic_allowed(db, latest, scope) or not latest.get("portraits"):
                continue
            if today(db) + 27000 > latest["budget"]:
                return OVERVIEW_WAIT
            if (
                now - read(db, key, 0) < 86400
                or portrait.read(db, scope)
                or db.execute(
                    "select 1 from repo_files where scope=? and kind='项目概览'", (scope,)
                ).fetchone()
            ):
                continue
            model = latest["model"]
            stamp = portrait.revision(db, scope)
            prompt = portrait.request(db, scope, sid, str(now))
            if not prompt:
                continue
            write(db, key, now)
            write(db, "overview_next", False)
        try:
            message, usage, error = adapter.complete(prompt, model)
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
            message, usage, error = "", {}, "概览生成失败"
        with db:
            db.execute("begin immediate")
            latest = options(db)
            allowed = (
                latest["enabled"]
                and latest.get("portraits")
                and scope in latest["allow"]
                and portrait.enabled(db, scope)
                and not portrait.read(db, scope)
            )
            if portrait.revision(db, scope) != stamp:
                error = "索引已更新，已丢弃旧概览"
            ok = portrait.finish(db, scope, sid, str(now), message if allowed else "")
            status = "项目概览已生成" if ok else error or "概览证据不足或范围变化"
            db.execute(
                "insert into learn_usage(day,model,created,inputs,cached,outputs,batch,status) values(?,?,?,?,?,?,?,?)",
                (
                    date.today().isoformat(),
                    model or "Codex 默认",
                    now,
                    usage.get("input_tokens", 0),
                    usage.get("cached_input_tokens", 0),
                    usage.get("output_tokens", 0),
                    1,
                    status,
                ),
            )
        return status
    return None


def worker_step(db):
    # Retain the turn across budget resets. Only actual attempts consume it.
    if read(db, "overview_next", True):
        overview = generate_overview(db)
        if overview and overview != OVERVIEW_WAIT:
            return overview
        return execute(db) or overview
    result = execute(db)
    if result and result != SESSION_WAIT:
        return result
    return generate_overview(db) or result


def local_revision(db):
    # Detect changes to explicit and inferred bindings even when the model is paused.
    pairs = db.execute("""select key,value from sync_config where key glob '*local.session.project.*'
      or key glob 'local.card.*' or key glob 'local.project.label.*' order by key""").fetchall()
    projects_list = db.execute("select * from projects order by 1,2").fetchall()
    jobs = db.execute(
        "select id,scope,name from learn_queue where state='local' order by id"
    ).fetchall()
    return wk.digest(json.dumps([pairs, projects_list, jobs]))


def process(db, home, action):
    setup(db)
    now = int(time.time())
    with db:
        db.execute("begin immediate")
        if read(db, "lease", 0) > now:
            return "任务进行中"
        paused = action == "worker" and not options(db)["enabled"]
        if (
            paused
            and not db.execute(
                "select 1 from learn_queue where state in ('review','running') limit 1"
            ).fetchone()
        ):
            if not db.execute("select 1 from learn_queue where state='local' limit 1").fetchone():
                return "未启用"
            if now < read(db, "recheck_at", 0) and local_revision(db) == read(db, "local_revision"):
                return "未启用"
        db.execute("update learn_queue set state='failed' where state='running'")
        write(db, "lease", now + 600)
    outcome = "暂无需要处理的内容"
    try:
        reconcile(db, home)
        merged = auto_merge(db, home)
        if paused:
            with db:
                write(db, "local_revision", local_revision(db))
                write(db, "recheck_at", now + 900)
            outcome = f"本地自动合入 {merged} 条"
            return outcome
        if action in ("scan", "worker"):
            info = scan(db, home, history=action == "scan")
            outcome = f"本地筛选新增 {info['queued']} 条"
        if action != "scan":
            result = worker_step(db) if action == "worker" else execute(db, manual=action == "run")
            if action == "worker" and not result:
                from workkit_app.application import traceability

                result = traceability.background_step(db, home)
            outcome = result or outcome
            auto_merge(db, home)
    except Exception as exc:
        db.rollback()
        outcome = "整理未完成 · " + type(exc).__name__
        with db:
            db.execute("update learn_queue set state='failed' where state='running'")
    finally:
        with db:
            write(db, "lease", 0)
            write(db, "last", outcome)
    return outcome


def launch(home, action):
    def background():
        with closing(wk.open_db()) as db:
            process(db, home, action)

    threading.Thread(target=background, daemon=True).start()


def decide(db, home, d, *, index=None, stamp=None):
    uid = d.get("id")
    command = d.get("choice")
    if not isinstance(uid, str):
        raise ValueError("任务无效")
    record = db.execute(
        "select k,scope,name,state,result from learn_queue where id=?", (uid,)
    ).fetchone()
    if not record:
        raise ValueError("记录已变化")
    k, original, name, status, body = record
    if command == "retry" and status == "failed":
        with db:
            db.execute("delete from learn_retry where id=?", (uid,))
            db.execute(
                "update learn_queue set state='pending' where id=? and state='failed'", (uid,)
            )
        return
    if command == "dismiss" and status in ("review", "pending", "failed"):
        with db:
            db.execute(
                "update learn_queue set state='dismissed' where id=? and state=?", (uid, status)
            )
        return
    if status != "review" or command != "accept":
        raise ValueError("刷新后重试")
    scope = d.get("scope")
    if not isinstance(scope, str):
        raise ValueError("请选择项目")
    rows, ps = index or projects.workspace_index(db, home)
    row = next((r for r in rows if r["key"] == k), None)
    if not row or (original != row["scope"] and scope != row["scope"]):
        raise ValueError("会话归属已变化，稍后重试")
    result = json.loads(body)
    fields = d.get("fields", {})
    allowed = {"knowledge", "preference", "summary", "next", "category", "related"}
    if not isinstance(fields, dict) or not fields.keys() <= allowed:
        raise ValueError("字段无效")
    for field, value in fields.items():
        if not isinstance(value, str) or not value or clean(value) != value or len(value) > 150:
            raise ValueError("内容含敏感信息或过长")
    if scope == "new":
        label = d.get("label", "").strip()
        if (
            not label
            or len(label) > 40
            or label != clean(label)
            or any(p["name"].casefold() == label.casefold() for p in ps)
        ):
            raise ValueError("请输入未使用的项目名")
        scope = wk.digest("learn:" + uid)
    elif not any(p["scope"] == scope for p in ps):
        raise ValueError("项目不可用")
    bind = scope != original or not row["assigned"]
    if bind:
        from workkit_app.infrastructure.attribution import thread_id
        from workkit_app.infrastructure.transcripts import lookup

        info = next(lookup(home, [k]), None)
        if not info:
            raise ValueError("原会话已不存在")
        binding = wk.binding_key(info[2], thread_id(info[1]) or k)
    with db:
        db.execute("begin immediate")
        if bind:
            db.execute("insert or replace into sync_config values(?,?)", (binding, scope))
        if not db.execute(
            "update learn_queue set state='accepted' where id=? and state='review'", (uid,)
        ).rowcount:
            raise ValueError("记录已变化")
        if d["scope"] == "new":
            db.execute("insert into projects values(?,?)", (label, scope))
        db.execute(
            "insert or replace into sync_config values(?,?)",
            ("local.card.mode." + scope, "project"),
        )
        for key, value in fields.items():
            if key in ("summary", "category", "related"):
                if stamp is not None:
                    marker = "auto." + key + "." + scope
                    previous = read(db, marker, {})
                    current = db.execute(
                        "select value from sync_config where key=?",
                        ("local.learn." + key + "." + scope,),
                    ).fetchone()
                    if stamp < previous.get("at", 0) or (
                        current and current[0] != previous.get("value")
                    ):
                        continue
                    write(db, marker, dict(at=stamp, value=value))
                db.execute(
                    "insert or replace into sync_config values(?,?)",
                    ("local.learn." + key + "." + scope, value),
                )
                continue
            kind = {"preference": "pref", "knowledge": "项目知识", "next": "待办"}[key]
            text = ("需求与决策·会话整理：" + value) if kind == "项目知识" else value
            if db.execute(
                "select 1 from events where scope=? and kind=? and body=?", (scope, kind, text)
            ).fetchone():
                continue
            if kind == "待办":
                from workkit_app.infrastructure.persistence import task_repository as tasks

                tasks.ensure(db, scope, uid)
                tasks.set_title(db, scope, uid, (result["category"] or "会话待办")[:40])
            wk.save(db, scope, uid, kind, text)
            if kind == "项目知识":
                db.execute(
                    "insert or ignore into note_sources select id,scope,?,'AI 整理',? from events where scope=? and sid=? and kind=? and body=?",
                    (k, int(time.time()), scope, uid, kind, text),
                )
        write(db, "feedback." + uid, dict(scope=scope, fields=fields, at=int(time.time())))
    if bind:
        projects.refresh_bindings(db, home)


def action(db, home, d):
    setup(db)
    op = d.get("command")
    if op == "config":
        configure(db, d)
    elif op in ("scan", "run"):
        launch(home, op)
    elif op == "review":
        decide(db, home, d)
    elif op == "evidence":
        row = db.execute("select items from learn_queue where id=?", (d.get("id"),)).fetchone()
        if row:
            return json.loads(row[0])
        raise ValueError("无记录")
    else:
        raise ValueError("操作无效")
    return {"ok": True}
