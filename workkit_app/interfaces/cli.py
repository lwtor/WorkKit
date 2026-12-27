"""WorkKit CLI and compatibility exports."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from workkit_app.application.skill_files import (
    TARGETS,
    annotate,
    apply,
    audit,
    change_copy,
    compare_hosts,
    file_key,
    inspect_skill,
    ledger,
    linked,
    ownership,
    plan,
    quality,
    registry,
)
from workkit_app.application.workspace_data import (
    duplicate_groups,
    handoff,
    project_action,
    project_commands,
    read_context,
    reader,
    review,
    scoped_read,
    serve_reader,
)
from workkit_app.infrastructure.snapshots import (
    DATABASES,
    backup,
    backup_plan,
    checksum,
    daily_backup,
    rehearse,
    snapshot,
    verify_backup,
)

__all__ = [
    "linked",
    "compare_hosts",
    "quality",
    "inspect_skill",
    "audit",
    "registry",
    "ledger",
    "file_key",
    "ownership",
    "annotate",
    "plan",
    "apply",
    "change_copy",
    "TARGETS",
    "duplicate_groups",
    "review",
    "project_commands",
    "project_action",
    "read_context",
    "scoped_read",
    "serve_reader",
    "handoff",
    "reader",
    "checksum",
    "snapshot",
    "backup",
    "verify_backup",
    "rehearse",
    "DATABASES",
]
HELP = {
    "package": "完整技能包导入、版本查询、预览分发与回滚",
    "compare": "只读对比 Codex 和 Claude 两个项目目标",
    "quality": "检查技能引用、同名和路径可迁移性",
    "demo": "用临时数据体验技能预览、任务接续和流程等待",
    "audit": "检查单文件技能目录",
    "plan": "只读预览某一宿主的分发差异",
    "apply": "创建缺失的技能副本",
    "update-copy": "更新未手改的托管技能",
    "rollback-copy": "恢复上一次托管版本",
    "review": "列出相似偏好供审阅",
    "folded": "查看折叠关系",
    "fold": "按审阅结果折叠重复偏好",
    "undo": "恢复折叠前的召回范围",
    "handoff": "预览或导出指定任务交接",
    "explain": "查看关键词和注入预算",
    "serve": "按行处理项目只读 JSON 请求",
    "query": "查询任务、事件或项目偏好",
    "backup-daily": "每天创建一份明文备份并演练恢复，列出过期候选，不自动删除",
    "backup-plan": "只读查看本机数据库备份范围和目标目录限制",
    "backup": "新建明文本机数据库备份",
    "verify-backup": "核对备份文件与清单",
    "rehearse": "在新目录演练数据恢复",
    "project": "管理本机目录映射",
    "template": "浏览、检查和启动本地流程模板",
    "flow": "预览、启动、推进和交接串行流程",
}


class CommandGroup:
    def __init__(self, parser):
        self.commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add_parser(self, name):
        return self.commands.add_parser(name, help=HELP[name], description=HELP[name])


def demo(wk, flows):
    """Exercise real operations with a disposable workspace and synthetic notes."""
    import tempfile

    original = wk.HOME
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wk.HOME = root / "state"
            project = root / "demo"
            source = root / "report"
            project.mkdir()
            source.mkdir()
            (source / "SKILL.md").write_text(
                "---\nname: report\ndescription: 汇总本周成果\n---\n列出交付物和证据。",
                encoding="utf8",
            )
            diff = compare_hosts(source, project)
            print("1 · 技能预览")
            for host, status in diff["counts"].items():
                print(f"  {host}  待创建 {status.get('create', 0)} 项")
            with closing(wk.open_db()) as db:

                def ask(session, text):
                    message = dict(
                        session_id=session,
                        cwd=str(project),
                        prompt=text,
                        hook_event_name="UserPromptSubmit",
                    )
                    return (
                        wk.handle(db, message)
                        .get("hookSpecificOutput", {})
                        .get("additionalContext", "")
                    )

                ask("demo-a", "新建任务：周报\n进度：已整理交付清单\n下一步：核对测试结果")
                print("\n2 · 会话 B 恢复会话 A 的任务")
                print(ask("demo-b", "继续任务：周报"))
                flows.setup(db)
                run = flows.start(
                    db,
                    dict(
                        name="周报",
                        steps=[
                            dict(id="facts", text="确认事实"),
                            dict(id="draft", text="生成草稿", needs=["facts"]),
                        ],
                    ),
                )
                key = run["id"]
                flows.advance(db, key, 0, "wait", "等待测试报告")
                flows.advance(db, key, 1, "resume", "报告已收到")
                flows.advance(db, key, 2, "done", "示例项目通过 8 项检查")
                ctx = flows.context(db, key)
                print("\n3 · 暂停、恢复和传递结果")
                print("  下一步", ctx["current"], " · 输入", ctx["inputs"]["facts"])
                finished = flows.advance(db, key, 3, "done", "草稿完成")
                print("  流程状态", finished["state"])
                print("  同步队列", db.execute("select count(*) from sync_events").fetchone()[0])
    finally:
        wk.HOME = original
    print("\n演示结束，临时目录已清理。")


def main():
    from workkit_app.interfaces import flow_cli

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    from workkit_app.application import flows
    from workkit_app.application import sessions as workkit

    parser = argparse.ArgumentParser(
        description="WorkKit · 本机技能、记忆与流程管理",
        epilog="示例  kit.py flow preview examples/release.json  |  kit.py query . tasks",
    )
    parser.add_argument("--version", action="version", version="WorkKit " + workkit.VERSION)
    commands = CommandGroup(parser)
    commands.add_parser("demo")
    commands.add_parser("quality").add_argument("source", type=Path)
    compare = commands.add_parser("compare")
    compare.add_argument("source", type=Path)
    compare.add_argument("project", type=Path)
    lint = commands.add_parser("audit")
    lint.add_argument("source", type=Path)
    for command in ("plan", "apply", "update-copy", "rollback-copy"):
        preview = commands.add_parser(command)
        preview.add_argument("source", type=Path)
        preview.add_argument("project", type=Path)
        preview.add_argument("--host", choices=TARGETS, required=True)
        if command in ("update-copy", "rollback-copy"):
            preview.add_argument("--revision", type=int, required=True)
    for command in ("review", "folded", "fold", "undo"):
        sub = commands.add_parser(command)
        if command in ("fold", "undo"):
            sub.add_argument("token")
    share = commands.add_parser("handoff")
    share.add_argument("directory", type=Path)
    share.add_argument("id")
    share.add_argument("--output", type=Path)
    share.add_argument("--token")
    explain = commands.add_parser("explain")
    explain.add_argument("directory", type=Path)
    explain.add_argument("text")
    explain.add_argument("--mode", choices=workkit.LIMITS, default="balanced")
    commands.add_parser("serve").add_argument("directory", type=Path)
    query = commands.add_parser("query")
    query.add_argument("directory", type=Path)
    query.add_argument("op", choices=("tasks", "checkpoint", "preferences"))
    query.add_argument("query", nargs="?", default="")
    query.add_argument("--page", type=int, default=1)
    daily = commands.add_parser("backup-daily")
    daily.add_argument("parent", type=Path)
    daily.add_argument("--keep-days", type=int, default=7)
    commands.add_parser("backup-plan").add_argument("folder", type=Path, nargs="?")
    restore = commands.add_parser("rehearse")
    restore.add_argument("source", type=Path)
    restore.add_argument("target", type=Path, nargs="?")
    restore.add_argument(
        "--check-only", action="store_true", help="只用临时目录检验当前版本能否读取备份"
    )
    for command in ("backup", "verify-backup"):
        commands.add_parser(command).add_argument("folder", type=Path)
    project_commands(commands)
    from workkit_app.interfaces import package_cli

    package_cli.register(commands)
    flow_cli.register(commands)
    flow_cli.register_templates(commands)
    args = parser.parse_args()
    try:
        if args.command == "package":
            print(json.dumps(package_cli.run(args), ensure_ascii=False, indent=2))
            return 0
        if args.command == "demo":
            demo(workkit, flows)
            return 0
        if args.command == "backup-daily":
            print(json.dumps(daily_backup(workkit.HOME, args.parent, args.keep_days), indent=2))
            return 0
        if args.command == "backup-plan":
            plan = backup_plan(workkit.HOME, args.folder)
            print(json.dumps(plan, indent=2))
            return int(bool(plan["blockers"]))
        if args.command == "rehearse":
            if args.check_only != (args.target is None):
                parser.error("请指定一个全新演练目录，或单独使用 --check-only")
            print(json.dumps(rehearse(args.source, args.target, workkit.HOME), indent=2))
            return 0
        if args.command in ("backup", "verify-backup"):
            result = (
                backup(workkit.HOME, args.folder)
                if args.command == "backup"
                else verify_backup(args.folder)
            )
            print(json.dumps(result, indent=2))
            return 0
        if args.command in ("update-copy", "rollback-copy"):
            result = change_copy(
                args.source, args.project, args.host, args.revision, args.command == "rollback-copy"
            )
            print(json.dumps(result))
            return 0
        if args.command in ("serve", "query", "explain", "handoff"):
            reader(args, workkit)
            return 0
        if args.command == "project":
            with closing(workkit.open_db()) as db:
                print(json.dumps(project_action(db, args, workkit), ensure_ascii=False, indent=2))
            return 0
        if args.command in ("review", "folded", "fold", "undo"):
            with closing(workkit.open_db()) as db:
                result = review(db, args.command, getattr(args, "token", None))
                print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "template":
            print(json.dumps(flow_cli.template_action(args, workkit), ensure_ascii=False, indent=2))
            return 0
        if args.command == "flow" and args.action == "preview":
            print(json.dumps(flows.preview(args.file), ensure_ascii=False, indent=2))
            return 0
        if args.command == "flow":
            with closing(workkit.open_db()) as db:
                print(json.dumps(flow_cli.run(db, args), ensure_ascii=False, indent=2))
            return 0
        if args.command == "compare":
            comparison = compare_hosts(args.source, args.project)
            print(json.dumps(comparison, ensure_ascii=False, indent=2))
            return int(
                any(
                    host["issues"]
                    for item in comparison["skills"]
                    for host in item["hosts"].values()
                )
            )
        if args.command == "quality":
            report = list(quality(args.source))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return int(any(row["issues"] for row in report))
        rows = (
            audit(args.source)
            if args.command == "audit"
            else (apply if args.command == "apply" else plan)(args.source, args.project, args.host)
        )
    except json.JSONDecodeError as exc:
        parser.error(f"JSON 第 {exc.lineno} 行，第 {exc.colno} 列格式错误")
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return int(any(row["issues"] for row in rows))
