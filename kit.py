"""Offline WorkKit commands. No imports from skill directories."""
import argparse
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
        with dest.open("xb") as output:
            output.write(content)
        row["status"] = "created"
    return rows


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


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import flows
    import workkit
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    lint = commands.add_parser("audit")
    lint.add_argument("source", type=Path)
    for command in ("plan", "apply"):
        preview = commands.add_parser(command)
        preview.add_argument("source", type=Path)
        preview.add_argument("project", type=Path)
        preview.add_argument("--host", choices=TARGETS, required=True)
    for command in ("review", "folded", "fold", "undo"):
        sub = commands.add_parser(command)
        if command in ("fold", "undo"):
            sub.add_argument("token")
    flows.register(commands)
    args = parser.parse_args()
    try:
        if args.command in ("review", "folded", "fold", "undo"):
            with closing(workkit.open_db()) as db:
                result=review(db,args.command,getattr(args,"token",None))
                print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "flow":
            with closing(workkit.open_db()) as db:
                print(json.dumps(flows.run(db, args), ensure_ascii=False, indent=2))
            return 0
        rows = (audit(args.source) if args.command == "audit" else
                (apply if args.command == "apply" else plan)(args.source, args.project, args.host))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return int(any(row["issues"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
