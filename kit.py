"""WorkKit CLI and compatibility exports."""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_files import (
    linked,
    inspect_skill,
    audit,
    registry,
    ledger,
    file_key,
    ownership,
    annotate,
    plan,
    apply,
    change_copy,
    TARGETS,
)
from workspace_data import (
    duplicate_groups,
    review,
    project_commands,
    project_action,
    read_context,
    scoped_read,
    serve_reader,
    handoff,
    reader,
)
from snapshots import (
    checksum,
    snapshot,
    backup,
    verify_backup,
    rehearse,
    DATABASES,
)


def main():
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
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
