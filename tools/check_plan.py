"""Inspect the canonical plan without changing the checkout or granting execution."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["docs/PLAN.md", "docs/HANDOFF.md", "docs/PLANNING.md", "AGENTS.md"]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf8").strip()


def parse(text):
    active = text.split("## 当前迭代\n", 1)[1].split("\n## ", 1)[0]
    version = re.findall(r"^\*\*计划版本 (P-\d+)", active, re.M)
    table = active.split("| 当前项 |", 1)[1].split("\n\n", 1)[0].splitlines()[2:]
    if len(version) != 1 or len(table) != 1:
        raise ValueError("计划版本或当前项不唯一")
    fields = [x.strip() for x in table[0].strip("|").split("|")]
    if len(fields) != 5 or not all(fields) or not re.fullmatch(r"[\w.-]+ r\d+", fields[0]):
        raise ValueError("当前任务缺少编号、修订或交接字段")
    if fields[1] == "执行中" and "无" in fields[2:4]:
        raise ValueError("执行中缺少执行代号或分支")
    if not re.search(r"^- " + version[0] + r" · ", active, re.M):
        raise ValueError("缺少对应决策记录")
    return version[0], fields


def main():
    git("fetch", "origin", "refs/heads/main")
    remote = git("rev-parse", "FETCH_HEAD")
    version, fields = parse(git("show", remote + ":docs/PLAN.md"))
    print("远端 main", remote, version, " | ".join(fields))
    print("当前分支", git("branch", "--show-current") or "分离 HEAD")
    print(git("log", "-3", "--oneline", remote))
    dirty = git("status", "--porcelain")
    if dirty:
        print("有本地改动，请检查 git status，勿覆盖")
    behind = git("rev-list", "--count", "HEAD.." + remote)
    diff = git("diff", "--name-only", remote, "--", *FILES)
    if behind != "0" or diff or git("status", "--porcelain", "--", *FILES):
        print("待核对，缺少远端提交", behind, "规划差异", diff or "请检查工作树")
        return 2
    print("规划文件与远端一致。是否可开工仍取决于授权、状态、修订、执行代号和分支。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError, IndexError, ValueError) as exc:
        print("无法核对计划，请保留本地工作并检查网络、权限和规划格式。", exc)
        raise SystemExit(1)
