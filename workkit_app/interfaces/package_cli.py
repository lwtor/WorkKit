"""Local package catalog and explicit project deployment commands."""

from argparse import ArgumentParser, Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from workkit_app.application.distribution import deploy
from workkit_app.application.packages import LIMIT, compare, import_folder, load
from workkit_app.application.skill_files import TARGETS
from workkit_app.infrastructure.catalog import catalog, versions
from workkit_app.infrastructure.git_source import extract


class Commands(Protocol):
    def add_parser(self, name: str) -> ArgumentParser: ...


def register(commands: Commands) -> None:
    group = commands.add_parser("package").add_subparsers(dest="operation", required=True)
    group.add_parser("import", help="导入单个本机技能目录").add_argument("folder", type=Path)
    remote = group.add_parser("git", help="从 Git 默认分支的已提交目录导入")
    remote.add_argument("repository")
    remote.add_argument("directory")
    group.add_parser("list", help="按导入顺序查看版本及来源").add_argument("name", nargs="?")
    diff = group.add_parser("diff", help="对比两个已导入版本，包含文本内容")
    for field in ("name", "before", "after"):
        diff.add_argument(field)
    for op, label in (
        ("deploy", "预览分发，传入 --confirm 后执行"),
        ("export", "导出到不存在的新目录"),
        ("show", "查看文件摘要"),
    ):
        cmd = group.add_parser(op, help=label)
        cmd.add_argument("name")
        cmd.add_argument("revision", help="完整版本摘要，deploy 另支持 previous 或 off")
        if op == "deploy":
            cmd.add_argument("project", type=Path)
            cmd.add_argument("host", choices=TARGETS)
            cmd.add_argument("--confirm")
        if op == "export":
            cmd.add_argument("destination", type=Path)


def run(args: Namespace) -> object:
    op = args.operation
    if op == "git":
        with TemporaryDirectory() as tmp:
            folder, origin = extract(args.repository, args.directory, Path(tmp), LIMIT)
            with catalog() as db:
                return dict(import_folder(db, folder, origin), origin=origin)
    with catalog() as db:
        if op == "import":
            return import_folder(db, args.folder)
        if op == "diff":
            return compare(load(db, args.name, args.before), load(db, args.name, args.after))
        if op == "list":
            return versions(db, args.name)
        if op == "deploy":
            return deploy(db, args.project, args.host, args.name, args.revision, args.confirm)
        snapshot = load(db, args.name, args.revision)
        if op == "export":
            snapshot.write(args.destination / snapshot.name)
        return snapshot.manifest()
