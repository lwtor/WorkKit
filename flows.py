"""Local serial procedures. Input text is data, never shell code."""
import html
import json
import os
import re
import time
import uuid


def setup(db):
    db.execute("""create table if not exists runs(
        id text primary key, spec text not null, state text not null,
        position integer not null, revision integer not null, updated integer not null)""")
    db.execute("""create table if not exists run_log(
        run text, revision integer, position integer, action text, note text,
        stamp integer, primary key(run,revision))""")
    db.execute("create index if not exists by_updated on runs(updated desc)")


def check_text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Expected nonempty text up to {limit} characters")
    return value


def validate(spec):
    if not isinstance(spec, dict) or set(spec) - {"name", "rules", "steps"}:
        raise ValueError("Expected name, optional rules and steps")
    check_text(spec.get("name"), 100)
    if "rules" in spec:
        check_text(spec["rules"], 2000)
    steps = spec.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 100:
        raise ValueError("Expected 1 to 100 steps")
    seen = set()
    parsed = []
    for number, raw in enumerate(steps,1):
        if isinstance(raw,str):
            raw=dict(id=f"step-{number}",text=raw)
        if not isinstance(raw,dict) or set(raw)-{"id","text","needs"}:
            raise ValueError(f"Invalid step {number}")
        key=check_text(raw.get("id"),40)
        if not re.fullmatch("[a-z][a-z0-9_-]*",key) or key in seen:
            raise ValueError(f"Invalid or duplicate step id at {number}")
        text=check_text(raw.get("text"),500)
        needs=raw.get("needs",[])
        if (not isinstance(needs,list) or any(not isinstance(n,str) or n not in seen for n in needs)
                or len(set(needs))!=len(needs)):
            raise ValueError(f"Expected distinct earlier step ids at {number}")
        seen.add(key)
        parsed.append(dict(id=key,text=text,needs=needs))
    return parsed


def start(db, spec):
    validate(spec)
    key = uuid.uuid4().hex
    with db:
        db.execute("insert into runs values(?,?,'active',0,0,?)",
                   (key, json.dumps(spec, ensure_ascii=False), int(time.time())))
    return show(db, key)


def show(db, key, history=True):
    row = db.execute("select spec,state,position,revision,updated from runs where id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("Unknown run")
    raw, state, pos, rev, updated = row
    spec = json.loads(raw)
    steps = validate(spec)
    result = dict(id=key, name=spec["name"], state=state, completed=pos,
                  total=len(steps), revision=rev, updated=updated,
                  current=steps[pos]["text"] if state in ("active","waiting") else None)
    if result["current"]:
        result["step_id"]=steps[pos]["id"]
        result["needs"]=steps[pos]["needs"]
    if history:
        result["spec"] = spec
        result["history"] = [dict(revision=r, step=p+1, action=a, note=n, time=t)
            for r,p,a,n,t in db.execute(
                "select revision,position,action,note,stamp from run_log where run=? and revision<=? order by revision",
                (key, rev))]
    return result


def repeat(db,key):
    row=db.execute("select spec from runs where id=?",(key,)).fetchone()
    if row is None:
        raise ValueError("Unknown source run")
    return start(db,json.loads(row[0]))


def recent(db):
    return [show(db, key, False) for key, in db.execute(
        "select id from runs order by updated desc,rowid desc limit 30")]


TRANSITIONS = {
    "active": {"done": "active", "wait": "waiting", "cancel": "cancelled"},
    "waiting": {"resume": "active", "cancel": "cancelled"},
}


def advance(db, key, revision, action, note):
    check_text(note, 2000)
    with db:
        db.execute("begin immediate")
        item = show(db, key, False)
        if item["revision"] != revision:
            raise ValueError("Stale revision, read flow show again")
        state = TRANSITIONS.get(item["state"], {}).get(action)
        if not state:
            raise ValueError("Action unavailable in current state")
        if action=="done":
            context(db,key)
        pos = item["completed"]
        stamp = int(time.time())
        db.execute("insert into run_log values(?,?,?,?,?,?)",
                   (key, revision+1, pos, action, note, stamp))
        pos += int(action == "done")
        if pos == item["total"]:
            state = "completed"
        db.execute("update runs set state=?,position=?,revision=?,updated=? where id=?",
                   (state, pos, revision+1, stamp, key))
        return show(db, key)


def parse_spec(raw):
    def unique(pairs):
        value=dict(pairs)
        if len(value)!=len(pairs):
            raise ValueError("Duplicate JSON key")
        return value
    if len(raw)>262144:
        raise ValueError("Flow file exceeds 256 KiB")
    spec=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique)
    validate(spec)
    return spec


def load_spec(path):
    with open(path,"rb") as stream:
        return parse_spec(stream.read(262145))


def preview(path):
    spec=load_spec(path)
    return dict(name=spec["name"],rules=spec.get("rules",""),steps=validate(spec))


def context(db,key):
    item=show(db,key,False)
    if not item["current"]:
        raise ValueError("Run has ended")
    spec=json.loads(db.execute("select spec from runs where id=?",(key,)).fetchone()[0])
    positions={step["id"]:i for i,step in enumerate(validate(spec))}
    inputs={}
    for name in item["needs"]:
        rows=db.execute("""select note from run_log where run=? and position=?
            and action='done' and revision<=? limit 2""",
            (key,positions[name],item["revision"])).fetchall()
        if len(rows)!=1:
            raise ValueError("Missing or ambiguous output: "+name)
        inputs[name]=check_text(rows[0][0],2000)
    return dict(item,rules=spec.get("rules",""),inputs=inputs)


def export_run(db,key,path):
    """Export local data only on request. Keep all user content in escaped preformatted blocks."""
    item=show(db,key)
    if not path.lower().endswith(".md"):
        raise ValueError("Expected a new .md file")
    def block(value):
        return "\n<pre>"+html.escape(value)+"</pre>\n"
    labels={"done":"已完成","wait":"等待","resume":"恢复","cancel":"取消"}
    spec=item["spec"]
    content=["# WorkKit 流程交接",block(item["name"]),
             f'编号 `{item["id"]}` · 版本 {item["revision"]} · {item["state"]}',
             f'已完成 {item["completed"]}/{item["total"]} 步',"","## 必读规则",
             block(spec.get("rules","无")),"## 步骤"]
    for index,step in enumerate(validate(spec),1):
        flag="x" if index<=item["completed"] else " "
        content.extend([f'- [{flag}] {index}. `{step["id"]}`',block(step["text"])])
    content.append("## 操作记录")
    for entry in item["history"]:
        stamp=time.strftime("%Y-%m-%d %H:%M:%S UTC",time.gmtime(entry["time"]))
        content.append(f'### 第 {entry["step"]} 步 · {labels[entry["action"]]} · {stamp}')
        note=entry["note"]
        if len(note)>240:
            content.extend(["","<details><summary>展开完整说明</summary>",block(note),"</details>",""])
        else:
            content.append(block(note))
    with open(path,"x",encoding="utf8",opener=lambda name,flags:os.open(name,flags,0o600)) as stream:
        stream.write("\n".join(content))
    return dict(id=key,revision=item["revision"],exported=True)


def register(commands):
    flow = commands.add_parser("flow").add_subparsers(dest="action", required=True)
    export=flow.add_parser("export")
    export.add_argument("id")
    export.add_argument("file")
    flow.add_parser("preview").add_argument("file")
    flow.add_parser("context").add_argument("id")
    flow.add_parser("start").add_argument("file")
    flow.add_parser("repeat").add_argument("id")
    flow.add_parser("show").add_argument("id")
    for action in ("done", "wait", "resume", "cancel"):
        cmd = flow.add_parser(action)
        cmd.add_argument("id")
        cmd.add_argument("revision", type=int)
        cmd.add_argument("note")
    flow.add_parser("list")


def run(db, args):
    setup(db)
    if args.action=="repeat":
        return repeat(db,args.id)
    if args.action=="export":
        return export_run(db,args.id,args.file)
    if args.action == "start":
        return start(db,load_spec(args.file))
    if args.action=="context":
        return context(db,args.id)
    if args.action == "list":
        return recent(db)
    if args.action != "show":
        return advance(db, args.id, args.revision, args.action, args.note)
    return show(db, args.id)


def overview(db):
    setup(db)
    groups = {}
    for name, states in (("open", ("active","waiting")), ("closed", ("completed","cancelled"))):
        items = []
        for key, in db.execute("""select id from runs where state in (?,?)
                order by updated desc,rowid desc limit 15""", states):
            item = show(db, key, False)
            last = db.execute("select substr(note,1,180) from run_log where run=? and revision=?",
                              (key, item["revision"])).fetchone()
            item["last"] = last[0] if last else ""
            items.append(item)
        groups[name] = items
    return groups


def templates(folder):
    import hashlib
    from pathlib import Path
    from skill_files import linked
    root=Path(folder)
    if linked(root) or not root.is_dir():
        raise ValueError("Expected a trusted local template directory")
    entries={}
    for file in sorted(root.iterdir()):
        if file.suffix.lower()!=".json" or file.name.startswith("."):
            continue
        if linked(file) or not file.is_file():
            raise ValueError("Only ordinary template files are allowed")
        spec=load_spec(file)
        name=spec["name"].strip()
        key=name.casefold()
        if key in entries:
            raise ValueError("Duplicate template name: "+name)
        body=json.dumps([str(file.resolve()),spec],sort_keys=True).encode()
        entries[key]=dict(name=name,path=str(file.resolve()),steps=len(spec["steps"]),
                          token=hashlib.sha256(body).hexdigest(),spec=spec)
    return entries


def template_action(args,wk):
    from contextlib import closing
    entries=templates(args.folder)
    if args.operation=="list":
        return [{k:v for k,v in item.items() if k!="spec"} for item in entries.values()]
    entry=entries.get(args.name.strip().casefold())
    if not entry:
        raise ValueError("Unknown template name")
    if args.operation=="show":
        return entry
    if args.token!=entry["token"]:
        raise ValueError("Template changed. Review again.")
    with closing(wk.open_db()) as db:
        setup(db)
        return start(db,entry["spec"])


def register_templates(commands):
    group=commands.add_parser("template").add_subparsers(dest="operation",required=True)
    for op in ("list","show","start"):
        cmd=group.add_parser(op)
        cmd.add_argument("folder")
        if op!="list":
            cmd.add_argument("name")
        if op=="start":
            cmd.add_argument("token")
