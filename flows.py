"""Local serial procedures. Input text is data, never shell code."""
import json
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
    for step in steps:
        check_text(step, 500)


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
    steps = spec["steps"]
    result = dict(id=key, name=spec["name"], state=state, completed=pos,
                  total=len(steps), revision=rev, updated=updated,
                  current=steps[pos] if state in ("active","waiting") else None)
    if history:
        result["spec"] = spec
        result["history"] = [dict(revision=r, step=p+1, action=a, note=n, time=t)
            for r,p,a,n,t in db.execute(
                "select revision,position,action,note,stamp from run_log where run=? and revision<=? order by revision",
                (key, rev))]
    return result


def recent(db):
    return [show(db, key, False) for key, in db.execute(
        "select id from runs order by updated desc,rowid desc limit 30")]


def register(commands):
    flow = commands.add_parser("flow").add_subparsers(dest="action", required=True)
    flow.add_parser("start").add_argument("file")
    flow.add_parser("show").add_argument("id")
    flow.add_parser("list")


def run(db, args):
    setup(db)
    if args.action == "start":
        with open(args.file, "rb") as f:
            data = f.read(262145)
        if len(data) > 262144:
            raise ValueError("Flow file exceeds 256 KiB")
        return start(db, json.loads(data.decode("utf-8-sig")))
    if args.action == "list":
        return recent(db)
    return show(db, args.id)
