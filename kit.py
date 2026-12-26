"""Offline WorkKit commands. No imports from skill directories."""
import argparse
import sqlite3
import html
import os
import tempfile
import shutil
import sys
from contextlib import closing
import hashlib
import stat
import json
import re
from pathlib import Path


def linked(path):
    try:
        mode = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(mode.st_mode) or bool(
        getattr(mode, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def inspect_skill(path):
    issues = []
    fields = {}
    raw = b""
    if linked(path) or linked(path.parent) or not path.is_file():
        issues.append("unreadable")
    else:
        try:
            with path.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                issues.append("too-large")
            else:
                lines = raw.decode("utf-8-sig").splitlines()
                if not lines or lines[0] != "---" or "---" not in lines[1:]:
                    issues.append("frontmatter")
                else:
                    end = lines.index("---", 1)
                    for line in lines[1:end]:
                        key, sep, value = line.partition(":")
                        if sep and key in ("name", "description"):
                            if key in fields:
                                issues.append("duplicate-" + key)
                            fields[key] = value.strip().strip("'\"").strip()
                    if not any(line.strip() for line in lines[end+1:]):
                        issues.append("empty-body")
        except (OSError, UnicodeError):
            issues.append("unreadable")
    name = fields.get("name", "")
    desc = fields.get("description", "")
    if len(name) > 64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name):
        issues.append("name")
    elif name != path.parent.name:
        issues.append("directory-mismatch")
    if not desc or len(desc) > 1024 or desc.startswith(("#", "|", ">")):
        issues.append("description")
    return dict(sha256=hashlib.sha256(raw).hexdigest(), path=str(path), name=name, description=desc, issues=issues)


def audit(root):
    if linked(root) or not root.is_dir():
        raise ValueError("Expected a local skill directory")
    if (root / "SKILL.md").exists():
        paths = [root / "SKILL.md"]
    else:
        paths = [p / "SKILL.md" for p in sorted(root.iterdir())
                 if not p.name.startswith(".") and (linked(p) or p.is_dir())]
    if not paths:
        raise ValueError("No skills found")
    return [inspect_skill(p) for p in paths]


TARGETS = {"codex": ".agents", "claude": ".claude"}


def registry():
    import workkit as wk
    return wk.HOME/"deployments.sqlite"


def ledger():
    path=registry()
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    db=sqlite3.connect(path)
    db.execute("""create table if not exists deployed(
        target text primary key, source text, sha text, revision integer,
        previous blob)""")
    return db


def file_key(path):
    return hashlib.sha256(os.path.normcase(str(path.resolve())).encode()).hexdigest()


def ownership(dest):
    if not registry().is_file():
        return None
    uri=registry().resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        return db.execute("select source,sha,revision from deployed where target=?",
                          (file_key(dest),)).fetchone()


def annotate(row,source,dest):
    record=ownership(dest)
    row["managed"]=bool(record)
    if not record:
        return
    original,sha,revision=record
    row["revision"]=revision
    row["source_changed"]=sha!=row["sha256"]
    if not dest.exists():
        row["target_changed"]=True
        return
    row["target_changed"]=dest.stat().st_size>65536 or hashlib.sha256(dest.read_bytes()).hexdigest()!=sha
    if original!=file_key(source):
        row["issues"]=["different-source"]
    elif row["target_changed"]:
        row["issues"]=["target-edited"]
    elif row["source_changed"]:
        row["status"]="update-available"
        row["issues"]=["explicit-update-required"]
        return
    if row["issues"]:
        row["status"]="conflict"


def plan(root, project, host):
    if not project.is_dir() or linked(project):
        raise ValueError("Expected an existing project directory")
    rows = audit(root)
    for row in rows:
        source = Path(row["path"])
        if row["issues"]:
            row["status"] = "invalid"
            continue
        if any(p != source for p in source.parent.iterdir()):
            row["issues"].append("additional-files")
        base = project / TARGETS[host]
        dest = base / "skills" / row["name"] / "SKILL.md"
        row["destination"] = str(dest)
        for folder in (base, dest.parent.parent, dest.parent):
            if linked(folder) or (folder.exists() and not folder.is_dir()):
                row["issues"].append("unsafe-directory")
                break
        if row["issues"]:
            row["status"] = "blocked"
        elif linked(dest) or (dest.exists() and not dest.is_file()):
            row["status"] = "blocked"
            row["issues"].append("unsafe-target")
        elif not dest.exists():
            row["status"] = "create"
        elif dest.stat().st_size <= 65536 and dest.read_bytes() == source.read_bytes():
            row["status"] = "unchanged"
        else:
            row["status"] = "conflict"
            row["issues"].append("local-changes")
        if row["status"]!="blocked":
            annotate(row,source,dest)
    return rows


def apply(root, project, host):
    rows = plan(root, project, host)
    if any(row["issues"] for row in rows):
        return rows
    for row in rows:
        if row["status"] != "create":
            continue
        source = Path(row["path"])
        dest = Path(row["destination"])
        content = source.read_bytes()
        if hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise ValueError("Source changed, preview again")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if plan(source.parent, project, host) != [row]:
            raise ValueError("Plan changed, preview again")
        if not dest.resolve().is_relative_to(project.resolve()):
            raise ValueError("Destination outside project")
        with closing(ledger()) as db, db:
            db.execute("begin immediate")
            with dest.open("xb") as output:
                output.write(content)
            revision=row.get("revision",0)+1
            db.execute("insert or replace into deployed values(?,?,?,?,null)",
                       (file_key(dest),file_key(source),row["sha256"],revision))
            row.update(status="created",managed=True,revision=revision)
    return rows


def change_copy(source_dir, project, host, revision, rollback=False):
    rows=plan(source_dir,project,host)
    if len(rows)!=1 or not (source_dir/"SKILL.md").is_file():
        raise ValueError("Specify exactly one skill directory")
    row=rows[0]
    if not row.get("managed") or row.get("revision")!=revision:
        raise ValueError("Unmanaged copy or stale revision")
    allowed=("unchanged","update-available") if rollback else ("update-available",)
    if row["status"] not in allowed:
        raise ValueError("No eligible change")
    dest=Path(row["destination"])
    source=Path(row["path"])
    key=file_key(dest)
    if not dest.resolve().is_relative_to(project.resolve()) or dest.stat().st_nlink!=1:
        raise ValueError("Unexpected target")
    with closing(ledger()) as db, db:
        db.execute("begin immediate")
        stored=db.execute("select sha,previous from deployed where target=? and revision=? and source=?",
                          (key,revision,file_key(source))).fetchone()
        if not stored:
            raise ValueError("Refresh the plan")
        digest,previous=stored
        old=dest.read_bytes()
        if hashlib.sha256(old).hexdigest()!=digest:
            raise ValueError("Target edited")
        new=previous if rollback else source.read_bytes()
        if new is None:
            raise ValueError("No backup available")
        sha=hashlib.sha256(new).hexdigest()
        if not rollback and sha!=row["sha256"]:
            raise ValueError("Source changed")
        if sha==digest:
            raise ValueError("No content change")
        # Commit the recovery copy before touching the project file.
        db.execute("create table if not exists recovery(target text primary key,revision integer,content blob)")
        db.execute("insert or replace into recovery values(?,?,?)",(key,revision,old))
        db.commit()
        db.execute("begin immediate")
        if plan(source_dir,project,host)!=rows:
            raise ValueError("Plan changed")
        handle=tempfile.NamedTemporaryFile(dir=dest.parent,delete=False)
        temp=Path(handle.name)
        try:
            with handle as output:
                output.write(new)
                output.flush()
                os.fsync(output.fileno())
            if linked(dest) or dest.read_bytes()!=old or file_key(dest)!=key:
                raise ValueError("Destination changed")
            os.replace(temp,dest)
            db.execute("update deployed set sha=?,revision=?,previous=? where target=?",
                       (sha,revision+1,old,key))
            db.execute("delete from recovery where target=?",(key,))
        finally:
            temp.unlink(missing_ok=True)
    return dict(status="rolled-back" if rollback else "updated",revision=revision+1,sha256=sha)


def duplicate_groups(db):
    """Only whitespace variants within the same scope are candidates."""
    db.create_function("compact", 1, lambda body: " ".join(body.split()))
    sql = """select scope,compact(body)
             from events where kind='pref' and id not in (select hidden from folds) and id not in (select kept from folds)
             group by scope,compact(body) having count(*)>1 order by max(id) desc limit 50"""
    groups = []
    for scope, text in db.execute(sql):
        records = [dict(id=i, body=b) for i,b in db.execute(
            """select id,body from events where scope=? and kind='pref'
            and compact(body)=? and id not in (select hidden from folds) and id not in (select kept from folds) order by id desc""",
            (scope,text))]
        if len(records)<2:
            continue
        token = hashlib.sha256(json.dumps([scope,records]).encode()).hexdigest()
        groups.append(dict(scope=scope, keep=records[0]["id"], records=records, token=token))
    return groups


def review(db, action, token):
    if action=="review":
        return duplicate_groups(db)
    if action=="folded":
        return [dict(hidden=h, kept=k, token=t) for h,k,t in
                db.execute("select hidden,kept,token from folds order by kept desc")]
    with db:
        db.execute("begin immediate")
        if action=="undo":
            changed = db.execute("delete from folds where token=?", (token,)).rowcount
            if not changed:
                raise ValueError("No matching fold")
            return dict(restored=changed)
        if action!="fold":
            raise ValueError("Unknown operation")
        for group in duplicate_groups(db):
            if group["token"]==token:
                keep = group["keep"]
                db.executemany("insert into folds values(?,?,?)",
                    [(entry["id"],keep,token) for entry in group["records"][1:]])
                return dict(kept=keep,token=token)
        raise ValueError("Group changed or missing, review again")


def project_commands(commands):
    project = commands.add_parser("project").add_subparsers(dest="operation",required=True)
    project.add_parser("list")
    for action in ("create","preview","link","unlink"):
        cmd = project.add_parser(action)
        cmd.add_argument("alias")
        cmd.add_argument("directory",type=Path)
        if action=="link":
            cmd.add_argument("token")


def project_action(db, args, wk):
    if args.operation=="list":
        return [dict(alias=a,scope=w,linked=n) for a,w,n in db.execute(
            """select p.alias,p.scope,count(l.directory) from projects p
            left join project_links l on p.scope=l.scope group by p.alias order by p.alias""")]
    alias=args.alias
    if not re.fullmatch(r"[a-z0-9一-龥_-]{1,40}",alias):
        raise ValueError("Use a short lowercase project alias")
    if not args.directory.is_dir():
        raise ValueError("Directory missing")
    path=wk.directory_id(args.directory)
    with db:
        db.execute("begin immediate")
        row=db.execute("select scope from projects where alias=?",(alias,)).fetchone()
        existing=db.execute("select scope from project_links where directory=?",(path,)).fetchone()
        owner=db.execute("select alias from projects where scope=?",(path,)).fetchone()
        if args.operation=="create":
            if row or owner or existing:
                raise ValueError("Alias or directory already in use")
            db.execute("insert into projects values(?,?)",(alias,path))
            return dict(alias=alias,scope=path)
        if not row:
            raise ValueError("Unknown project")
        target=row[0]
        if args.operation=="unlink":
            if existing!=row:
                raise ValueError("No matching link")
            db.execute("delete from project_links where directory=?",(path,))
            return dict(restored=path)
        if owner or existing:
            raise ValueError("Already a project root or linked directory")
        def summary(w):
            n,latest=db.execute("select count(*),max(id) from events where scope=?",(w,)).fetchone()
            tasks=db.execute("select count(*) from tasks where scope=?",(w,)).fetchone()[0]
            return dict(scope=w,records=n,latest=latest,tasks=tasks)
        plan=dict(alias=alias,original=summary(path),effective=summary(target),
                  network=False,mode="redirect without moving records")
        token=wk.digest(json.dumps(plan,sort_keys=True))
        if args.operation=="preview":
            return dict(plan,token=token)
        if args.operation!="link" or args.token!=token:
            raise ValueError("Expected current preview token")
        db.execute("insert into project_links values(?,?)",(path,target))
        return dict(linked=path,scope=target)


def read_context(db, scope, request):
    """Host adapters only pass a query. Scope is pinned by the launcher."""
    if not isinstance(request,dict) or set(request)-{"op","query","page"}:
        raise ValueError("Invalid request fields")
    op=request.get("op")
    text=request.get("query","")
    page=request.get("page",1)
    if type(page) is not int or not 1<=page<=100000 or not isinstance(text,str) or len(text)>120:
        raise ValueError("Invalid query or page")
    offset=(page-1)*10
    if op=="tasks":
        rows=[dict(id=t[:12],name=n) for t,n in db.execute(
            """select task,coalesce(title,'未命名') from task_index
            where scope=? and archived=0 and instr(lower(coalesce(title,'未命名')),lower(?))
            order by updated desc,task limit 11 offset ?""",(scope,text,offset))]
    elif op=="preferences":
        if not text.strip():
            raise ValueError("Preference search needs a term")
        rows=[dict(id=i,text=b[:600],truncated=len(b)>600) for i,b in db.execute(
            """select id,body from events where scope=? and kind='pref'
            and id not in (select hidden from folds) and instr(lower(body),lower(?))
            order by id desc limit 11 offset ?""",(scope,text,offset))]
    elif op=="checkpoint":
        if not re.fullmatch("[0-9a-f]{12}",text):
            raise ValueError("Expected a 12-character task id")
        ids=db.execute("""select task from task_index where scope=? and archived=0
            and task like ? limit 2""",(scope,text+"%")).fetchall()
        if len(ids)!=1:
            raise ValueError("Unknown or ambiguous task")
        rows=[dict(id=i,kind=k,text=b[:600],truncated=len(b)>600) for i,k,b in db.execute(
            """select id,kind,body from events where scope=? and sid=?
            and kind in ('下一步','进度','约束','决策','待办') order by id desc limit 11 offset ?""",
            (scope,ids[0][0],offset))]
    else:
        raise ValueError("Unknown operation")
    return dict(protocol=1,page=page,more=len(rows)>10,items=rows[:10])


def scoped_read(db, directory, scope, request, wk):
    with db:
        db.execute("begin")
        if not directory.is_dir() or wk.project_scope(db,directory)!=scope:
            raise ValueError("Project mapping changed. Restart WorkKit.")
        return read_context(db,scope,request)


def serve_reader(db, directory, scope, source, output, wk):
    while True:
        line=source.readline(4097)
        if not line:
            return
        try:
            if len(line)>4096:
                while line and not line.endswith(b"\n"):
                    line=source.readline(4097)
                raise ValueError("Line too long")
            result=scoped_read(db,directory,scope,json.loads(line.decode("utf8")),wk)
        except (ValueError,RecursionError):
            result=dict(protocol=1,error="invalid_request")
        print(json.dumps(result),file=output,flush=True)


def handoff(db,scope,key,wk,output=None,expected=None):
    if not re.fullmatch("[a-f0-9]{12}",key):
        raise ValueError("Expected 12-character task id")
    with db:
        db.execute("begin")
        rows=db.execute("""select task from task_index where scope=? and archived=0
                        and task like ? limit 2""",(scope,key+"%")).fetchall()
        if len(rows)!=1:
            raise ValueError("Unknown or ambiguous active task")
        notes=list(wk.task_lines(db,scope,rows[0][0]))
    if not notes:
        raise ValueError("No notes for handoff")
    if any(wk.PRIVATE.search(line) or wk.SECRET.search(line) for line in notes):
        raise ValueError("Potentially private record. Review locally before handoff.")
    body=f"# WorkKit · {key}\n\n"+ "\n\n".join(
        "<pre>"+html.escape(line)+"</pre>" for line in notes)+"\n"
    token=wk.digest(body)
    if output is None:
        return dict(preview=body,token=token,records=len(notes))
    if token!=expected or output.suffix.lower()!=".md":
        raise ValueError("Expected a new .md file and matching preview token")
    with open(output,"x",encoding="utf8",newline="\n",opener=lambda name,flags:os.open(name,flags,0o600)) as stream:
        stream.write(body)
    return dict(exported=True,records=len(notes),token=token)


def reader(args,wk):
    if not args.directory.is_dir():
        raise ValueError("Project directory missing")
    path=wk.HOME/"state.sqlite"
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        scope=wk.project_scope(db,args.directory)
        if args.command=="handoff":
            result=handoff(db,scope,args.id,wk,args.output,args.token)
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return
        if args.command=="explain":
            report=wk.explain_preferences(db,scope,args.text,args.mode)
            print(json.dumps(report,ensure_ascii=False,indent=2))
            return
        if args.command=="serve":
            serve_reader(db,args.directory,scope,sys.stdin.buffer,sys.stdout,wk)
        else:
            request=dict(op=args.op,query=args.query,page=args.page)
            print(json.dumps(scoped_read(db,args.directory,scope,request,wk),ensure_ascii=False,indent=2))


DATABASES=("state.sqlite","deployments.sqlite")


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def snapshot(source,dest):
    if linked(source) or not source.is_file():
        raise ValueError("Expected a local database")
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        temp=Path(scratch)/"snapshot.sqlite"
        with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as src:
            with closing(sqlite3.connect(temp)) as out:
                src.backup(out)
                if out.execute("pragma journal_mode=delete").fetchone()!=("delete",):
                    raise ValueError("Cannot finalize backup journal")
                if out.execute("pragma integrity_check(1)").fetchone()!=("ok",):
                    raise ValueError("Database integrity check failed")
        with temp.open("rb") as reader, dest.open("xb") as writer:
            shutil.copyfileobj(reader,writer)
    return dict(bytes=dest.stat().st_size,sha256=checksum(dest))


def backup(home,folder):
    if not (home/"state.sqlite").is_file():
        raise ValueError("No WorkKit database")
    if folder.resolve().is_relative_to(home.resolve()):
        raise ValueError("Choose a private backup directory outside WorkKit")
    folder.mkdir(mode=0o700)
    files={}
    for name in DATABASES:
        source=home/name
        if source.exists():
            files[name]=snapshot(source,folder/name)
    manifest=dict(format=1,files=files)
    with (folder/"manifest.json").open("x",encoding="utf8") as stream:
        json.dump(manifest,stream,indent=2)
    return manifest


def verify_backup(folder):
    path=folder/"manifest.json"
    if linked(folder) or linked(path) or not path.is_file() or path.stat().st_size>4096:
        raise ValueError("Missing or invalid backup manifest")
    doc=json.loads(path.read_bytes())
    if not isinstance(doc,dict) or doc.get("format")!=1 or not isinstance(doc.get("files"),dict):
        raise ValueError("Invalid backup format")
    files=doc["files"]
    if "state.sqlite" not in files or set(files)-set(DATABASES):
        raise ValueError("Unexpected backup inventory")
    if {p.name for p in folder.iterdir()}!=set(files)|{"manifest.json"}:
        raise ValueError("Unexpected directory contents")
    for name,meta in files.items():
        source=folder/name
        if (linked(source) or not source.is_file() or
            meta!=dict(bytes=source.stat().st_size,sha256=checksum(source))):
            raise ValueError("Backup mismatch: "+name)
    return doc


def rehearse(source,target,home):
    manifest=verify_backup(source)
    for protected in (source,home):
        if target.resolve().is_relative_to(protected.resolve()):
            raise ValueError("Use a separate new rehearsal directory")
    summary={}
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage=Path(tmp)
        for name,meta in manifest["files"].items():
            path=stage/name
            with (source/name).open("rb") as reader,path.open("xb") as writer:
                shutil.copyfileobj(reader,writer)
            if checksum(path)!=meta["sha256"]:
                raise ValueError("Source changed during recovery")
            uri=path.resolve().as_uri()+"?mode=ro"
            with closing(sqlite3.connect(uri,uri=True)) as db:
                db.execute("pragma trusted_schema=off")
                if db.execute("pragma integrity_check(1)").fetchone()!=("ok",):
                    raise ValueError("Integrity check failed")
                if name=="state.sqlite":
                    summary["events"]=db.execute("select count(*) from events").fetchone()[0]
                    summary["tasks"]=db.execute("select count(*) from tasks").fetchone()[0]
                    summary["task_notes"]=db.execute("""select count(*) from events e
                        join tasks t on t.scope=e.scope and t.task=e.sid where e.kind!='pref'""").fetchone()[0]
                else:
                    summary["managed"]=db.execute("select count(*) from deployed").fetchone()[0]
        target.mkdir(mode=0o700)
        for name in manifest["files"]:
            with (stage/name).open("rb") as reader,(target/name).open("xb") as writer:
                shutil.copyfileobj(reader,writer)
            if checksum(target/name)!=manifest["files"][name]["sha256"]:
                raise ValueError("Restored copy differs")
    return dict(verified=True,counts=summary)


def main():
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import flows
    import workkit
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    lint = commands.add_parser("audit")
    lint.add_argument("source", type=Path)
    for command in ("plan", "apply", "update-copy", "rollback-copy"):
        preview = commands.add_parser(command)
        preview.add_argument("source", type=Path)
        preview.add_argument("project", type=Path)
        preview.add_argument("--host", choices=TARGETS, required=True)
        if command in ("update-copy","rollback-copy"):
            preview.add_argument("--revision",type=int,required=True)
    for command in ("review", "folded", "fold", "undo"):
        sub = commands.add_parser(command)
        if command in ("fold", "undo"):
            sub.add_argument("token")
    share=commands.add_parser("handoff")
    share.add_argument("directory",type=Path)
    share.add_argument("id")
    share.add_argument("--output",type=Path)
    share.add_argument("--token")
    explain=commands.add_parser("explain")
    explain.add_argument("directory",type=Path)
    explain.add_argument("text")
    explain.add_argument("--mode",choices=workkit.LIMITS,default="balanced")
    commands.add_parser("serve").add_argument("directory",type=Path)
    query=commands.add_parser("query")
    query.add_argument("directory",type=Path)
    query.add_argument("op",choices=("tasks","checkpoint","preferences"))
    query.add_argument("query",nargs="?",default="")
    query.add_argument("--page",type=int,default=1)
    restore=commands.add_parser("rehearse")
    restore.add_argument("source",type=Path)
    restore.add_argument("target",type=Path)
    for command in ("backup","verify-backup"):
        commands.add_parser(command).add_argument("folder",type=Path)
    project_commands(commands)
    flows.register(commands)
    args = parser.parse_args()
    try:
        if args.command=="rehearse":
            print(json.dumps(rehearse(args.source,args.target,workkit.HOME),indent=2))
            return 0
        if args.command in ("backup","verify-backup"):
            result=backup(workkit.HOME,args.folder) if args.command=="backup" else verify_backup(args.folder)
            print(json.dumps(result,indent=2))
            return 0
        if args.command in ("update-copy","rollback-copy"):
            result=change_copy(args.source,args.project,args.host,args.revision,args.command=="rollback-copy")
            print(json.dumps(result))
            return 0
        if args.command in ("serve","query","explain","handoff"):
            reader(args,workkit)
            return 0
        if args.command=="project":
            with closing(workkit.open_db()) as db:
                print(json.dumps(project_action(db,args,workkit),ensure_ascii=False,indent=2))
            return 0
        if args.command in ("review", "folded", "fold", "undo"):
            with closing(workkit.open_db()) as db:
                result=review(db,args.command,getattr(args,"token",None))
                print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command=="flow" and args.action=="preview":
            print(json.dumps(flows.preview(args.file), ensure_ascii=False, indent=2))
            return 0
        if args.command == "flow":
            with closing(workkit.open_db()) as db:
                print(json.dumps(flows.run(db, args), ensure_ascii=False, indent=2))
            return 0
        rows = (audit(args.source) if args.command == "audit" else
                (apply if args.command == "apply" else plan)(args.source, args.project, args.host))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return int(any(row["issues"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
