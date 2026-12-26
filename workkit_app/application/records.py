"""Task, workflow and memory operations shared by dashboard requests."""

import json
import re
import secrets
import time

from workkit_app.application import flows
from workkit_app.application import sessions as wk
from workkit_app.paths import DATA


def task_page(db, d):
    term = d.get("query", "")
    page = d.get("page", 1)
    mode = d.get("mode", "活跃")
    check(isinstance(term, str) and len(term) <= 120, "搜索最多 120 字")
    check(
        type(page) is int and 1 <= page <= 100000 and mode in ("活跃", "归档", "全部"),
        "无效的筛选条件",
    )
    sql = """select t.scope,t.task,coalesce(t.title,'未命名'),t.archived,t.updated,
           coalesce(p.alias,substr(t.scope,1,8)),
           (select substr(body,1,300) from ordered_notes where scope=t.scope and sid=t.task
            and kind='下一步' order by activity desc,id desc limit 1)
           from task_index t left join projects p on p.scope=t.scope
           where (?='全部' or t.archived=?) and
           (instr(lower(coalesce(t.title,'未命名')),lower(?))
            or instr(coalesce(p.alias,''),lower(?)) or instr(substr(t.scope,1,8),lower(?))
            or instr(substr(t.task,1,12),lower(?)))
           order by t.updated desc,t.scope,t.task limit 16 offset ?"""
    rows = [
        dict(
            scope=w,
            task=k,
            id=k[:12],
            title=t,
            archived=bool(a),
            updated=u // 1000000,
            project=p,
            next=n,
        )
        for w, k, t, a, u, p, n in db.execute(
            sql, (mode, mode == "归档", term, term, term, term, (page - 1) * 15)
        )
    ]
    return dict(rows=rows[:15], page=page, more=len(rows) > 15)


class Drafts:
    """Short-lived previews, serialized with other dashboard writes by LOCK."""

    def __init__(self):
        self.items = {}

    def prepare(self, db, d):
        source = d.get("source")
        if source == "paste":
            body = d.get("body")
            check(isinstance(body, str) and len(body.encode("utf8")) <= 65536, "清单最多 64 KiB")
            try:
                spec = flows.parse_spec(body.encode("utf8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSON 第 {exc.lineno} 行，第 {exc.colno} 列格式错误") from exc
        elif source == "builtin":
            catalog = builtin_flows()
            key = d.get("key")
            check(isinstance(key, str) and key in catalog, "请选择内置清单")
            spec = catalog[key]
        elif source == "repeat":
            key = d.get("key")
            check(isinstance(key, str), "缺少运行编号")
            row = db.execute("select spec from runs where id=?", (key,)).fetchone()
            check(row, "原运行不存在")
            spec = json.loads(row[0])
        else:
            raise ValueError("未知清单来源")
        steps = flows.validate(spec)
        if source == "paste":
            for line in [spec["name"], spec.get("rules", "")] + [x["text"] for x in steps]:
                check(
                    not wk.PRIVATE.search(line) and not wk.SECRET.search(line),
                    "请移除清单中的敏感信息",
                )
        now = time.monotonic()
        self.items = {k: v for k, v in self.items.items() if v[0] > now}
        while len(self.items) >= 16:
            self.items.pop(next(iter(self.items)))
        token = secrets.token_hex(24)
        self.items[token] = (now + 600, spec)
        return dict(token=token, name=spec["name"], rules=spec.get("rules", ""), steps=steps)

    def launch(self, db, token):
        check(isinstance(token, str), "需要先预览")
        value = self.items.pop(token, None)
        check(value and value[0] > time.monotonic(), "预览已使用或过期，请重新预览")
        flows.setup(db)
        return dict(id=flows.start(db, value[1])["id"])


DRAFTS = Drafts()


def builtin_flows():
    return json.loads((DATA / "starter_flows.json").read_bytes())


def flow_detail(db, key):
    check(isinstance(key, str) and re.fullmatch("[0-9a-f]{32}", key), "无效的流程编号")
    flows.setup(db)
    with db:
        db.execute("begin")
        item = flows.show(db, key, False)
        spec = json.loads(db.execute("select spec from runs where id=?", (key,)).fetchone()[0])
        item["steps"] = flows.validate(spec)
        item["rules"] = spec.get("rules", "")
        item["inputs"] = flows.context(db, key)["inputs"] if item["current"] else {}
        rows = db.execute(
            """select position,action,note,stamp,revision from run_log
                 where run=? order by revision desc limit 20""",
            (key,),
        )
        item["history"] = [
            dict(step=p + 1, action=a, note=n, time=t, revision=r) for p, a, n, t, r in rows
        ]
        return item


def flow_action(db, d):
    key = d.get("key")
    rev = d.get("revision")
    action = d.get("action")
    note = d.get("body")
    check(isinstance(key, str) and re.fullmatch("[0-9a-f]{32}", key), "无效的流程编号")
    check(type(rev) is int and rev >= 0, "无效版本")
    check(action in ("wait", "resume", "done", "cancel"), "无效的流程操作")
    check(isinstance(note, str) and 1 <= len(note.strip()) <= 2000, "请填写 1 至 2000 字说明")
    check(
        not wk.SECRET.search(note) and not wk.PRIVATE.search(note), "说明可能包含私人信息，请先移除"
    )
    if action == "cancel":
        check(d.get("confirmed") is True, "请确认结束流程")
    flows.setup(db)
    try:
        result = flows.advance(db, key, rev, action, note.strip())
    except ValueError as exc:
        if "Stale revision" in str(exc):
            raise ValueError("其他窗口已更新流程。请保留说明并重新查看。") from exc
        raise
    return dict(id=key, revision=result["revision"], state=result["state"])


def task_detail(db, d):
    scope = d.get("scope")
    task = d.get("task")
    page = d.get("page", 1)
    check(
        isinstance(scope, str)
        and isinstance(task, str)
        and type(page) is int
        and 1 <= page <= 100000,
        "无效的任务请求",
    )
    row = db.execute(
        """select coalesce(title,'未命名'),archived,coalesce(p.alias,substr(t.scope,1,8))
                      from task_index t left join projects p on p.scope=t.scope
                      where t.scope=? and t.task=?""",
        (scope, task),
    ).fetchone()
    check(row, "任务已不存在，请刷新列表")
    notes = [
        dict(id=i, kind=k, body=b, clipped=n > 2000)
        for i, k, b, n in db.execute(
            """
        select id,kind,substr(body,1,2000),length(body) from ordered_notes
        where scope=? and sid=? and kind in ('下一步','进度','约束','决策','待办')
        order by activity desc,id desc limit 11 offset ?""",
            (scope, task, (page - 1) * 10),
        )
    ]
    return dict(
        id=task[:12],
        title=row[0],
        archived=bool(row[1]),
        project=row[2],
        notes=notes[:10],
        more=len(notes) > 10,
        page=page,
    )


def memory_rev(db, i):
    row = db.execute(
        """select scope,sid,kind,body,exists(select 1 from muted_prefs where ref=events.id)
                      from events where id=?""",
        (i,),
    ).fetchone()
    return wk.digest(json.dumps(row)) if row else None


def change_memory(db, d):
    op = d["op"]
    body = d.get("body", "").strip()
    if op == "memory":
        check(
            0 < len(body) <= 4000 and not wk.SECRET.search(body) and not wk.PRIVATE.search(body),
            "内容为空、过长或可能含敏感信息",
        )
    db.execute("begin immediate")
    i = d.get("id")
    if i is None:
        check(op == "memory", "缺少记忆编号")
        scope = d.get("scope", "global")
        check(
            scope == "global"
            or (
                isinstance(scope, str)
                and db.execute("select 1 from projects where scope=?", (scope,)).fetchone()
            ),
            "请先登记项目别名",
        )
        check(
            not db.execute(
                "select 1 from events where scope=? and sid='policy' and kind='pref' and body=?",
                (scope, body),
            ).fetchone(),
            "该偏好已存在，请直接编辑已有记录",
        )
        wk.save(db, scope, "policy", "pref", body)
        return
    check(type(i) is int and d.get("rev") and memory_rev(db, i) == d["rev"])
    scope, kind, old = db.execute("select scope,kind,body from events where id=?", (i,)).fetchone()
    if op == "forget":
        db.execute("delete from terms where ref=?", (i,))
        db.execute("delete from events where id=?", (i,))
        return
    if old != body:
        db.execute("update events set body=? where id=?", (body, i))
        if kind == "pref":
            db.execute("delete from terms where ref=?", (i,))
            db.executemany(
                "insert into terms values(?,?,?)", [(scope, k, i) for k in wk.keys(body)]
            )
    if "muted" in d:
        check(kind == "pref" and type(d["muted"]) is bool, "仅偏好支持暂停")
        if d["muted"]:
            db.execute("insert or ignore into muted_prefs values(?)", (i,))
        else:
            db.execute("delete from muted_prefs where ref=?", (i,))


def search_memories(db, options, limit=25):
    query = options.get("query", "")
    scope = options.get("scope", "")
    category = options.get("category", "")
    page = options.get("page", 1)
    check(isinstance(query, str) and len(query) <= 250, "搜索最多 250 字")
    check(isinstance(scope, str) and len(scope) <= 64, "范围过长")
    check(type(page) is int and 1 <= page <= 1000000, "页码错误")
    check(category in ("", "全部", "偏好", "任务"), "分类错误")
    conditions, values = [], []
    if category in ("偏好", "任务"):
        conditions.append("kind='pref'" if category == "偏好" else "kind!='pref'")
    if scope:
        conditions.append("instr(scope,?)=1")
        values.append("global" if scope == "全局" else scope.lower())
    if query:
        conditions.append("(instr(lower(body),lower(?)) or instr(kind,?))")
        values.extend([query, query])
    where = " where " + " and ".join(conditions) if conditions else ""
    total = db.execute("select count(*) from events" + where, values).fetchone()[0]
    page = min(page, max(1, (total + limit - 1) // limit))
    sql = "select id,kind,scope,body from events" + where + " order by id desc limit ? offset ?"
    rows = [
        dict(id=i, kind=k, scope="全局" if w == "global" else w[:8], body=b, rev=memory_rev(db, i))
        for i, k, w, b in db.execute(sql, values + [limit, (page - 1) * limit])
    ]
    for row in rows:
        if row["kind"] == "pref":
            row["muted"] = bool(
                db.execute("select 1 from muted_prefs where ref=?", (row["id"],)).fetchone()
            )
            row["sources"] = [
                i
                for (i,) in db.execute(
                    "select source from pref_sources where pref=? order by source desc limit 20",
                    (row["id"],),
                )
            ]
    return dict(rows=rows, total=total, page=page, more=page * limit < total)


def check(condition, msg="内容已变化，请刷新后重试"):
    if not condition:
        raise ValueError(msg)
