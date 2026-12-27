"""Parse CLI arguments and dispatch procedure commands."""

from workkit_app.application.flows import (
    advance,
    context,
    export_run,
    gate,
    insights,
    load_spec,
    recent,
    repeat,
    search_runs,
    setup,
    show,
    start,
    templates,
)


def register(commands):
    flow = commands.add_parser("flow").add_subparsers(dest="action", required=True)
    export = flow.add_parser("export")
    export.add_argument("id")
    export.add_argument("file")
    flow.add_parser("preview").add_argument("file")
    flow.add_parser("context").add_argument("id")
    flow.add_parser("start").add_argument("file")
    flow.add_parser("repeat").add_argument("id")
    flow.add_parser("show").add_argument("id")
    for action in ("done", "wait", "resume", "cancel", "fail"):
        cmd = flow.add_parser(action)
        cmd.add_argument("id")
        cmd.add_argument("revision", type=int)
        cmd.add_argument("note")
    flow.add_parser("insights").add_argument("--page", type=int, default=1)
    check = flow.add_parser("gate", help="按前序步骤的输出预览条件判断，--apply 后才推进")
    check.add_argument("id")
    check.add_argument("revision", type=int)
    check.add_argument("dependency")
    check.add_argument("expected")
    check.add_argument("--apply", action="store_true")
    flow.add_parser("list")
    search = flow.add_parser("search")
    search.add_argument("query", nargs="?", default="")
    search.add_argument(
        "--state", choices=["active", "waiting", "failed", "completed", "cancelled"], default=""
    )
    search.add_argument("--page", type=int, default=1)


def run(db, args):
    setup(db)
    if args.action == "gate":
        return gate(db, args.id, args.revision, args.dependency, args.expected, args.apply)
    if args.action == "repeat":
        return repeat(db, args.id)
    if args.action == "insights":
        return insights(db, args.page)
    if args.action == "export":
        return export_run(db, args.id, args.file)
    if args.action == "start":
        return start(db, load_spec(args.file))
    if args.action == "context":
        return context(db, args.id)
    if args.action == "search":
        return search_runs(db, args.query, args.state, args.page)
    if args.action == "list":
        return recent(db)
    if args.action != "show":
        return advance(db, args.id, args.revision, args.action, args.note)
    return show(db, args.id)


def template_action(args, wk):
    from contextlib import closing

    entries = templates(args.folder)
    if args.operation == "list":
        return [{k: v for k, v in item.items() if k != "spec"} for item in entries.values()]
    entry = entries.get(args.name.strip().casefold())
    if not entry:
        raise ValueError("Unknown template name")
    if args.operation == "show":
        return entry
    if args.token != entry["token"]:
        raise ValueError("Template changed. Review again.")
    with closing(wk.open_db()) as db:
        setup(db)
        return start(db, entry["spec"])


def register_templates(commands):
    group = commands.add_parser("template").add_subparsers(dest="operation", required=True)
    for op in ("list", "show", "start"):
        cmd = group.add_parser(op)
        cmd.add_argument("folder")
        if op != "list":
            cmd.add_argument("name")
        if op == "start":
            cmd.add_argument("token")
