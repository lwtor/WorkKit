"""Revision-bound, read-only workflow context for explicit user prompts."""

import json
import re
from sqlite3 import Connection
from typing import Any

from workkit_app.application import flows
from workkit_app.domain.context import HEADER, size
from workkit_app.domain.privacy import PRIVATE, SECRET
from workkit_app.infrastructure.persistence import procedure_repository as runs

COMMAND = re.compile(r"流程交接 ([a-f0-9]{32}) v([0-9]{1,12})")
STALE = "流程不存在、已结束或已更新，请在本机工作台重新预览交接。"


def preview(db: Connection, key: str, revision: int, budget: int) -> dict[str, Any]:
    if (
        not isinstance(key, str)
        or type(revision) is not int
        or not re.fullmatch("[a-f0-9]{32}", key)
        or not 0 <= revision < 10**12
    ):
        raise ValueError("无效的流程或修订号")
    if not db.execute("select 1 from sqlite_master where type='table' and name='runs'").fetchone():
        return dict(context=STALE)
    row = runs.get(db, key).fetchone()
    if not row or row[3] != revision or row[1] not in ("active", "waiting"):
        return dict(context=STALE)
    item = flows.context(db, key)
    data = dict(
        流程=item["name"],
        修订号=revision,
        当前步骤=item["current"],
        步骤编号=item["step_id"],
        规则=item["rules"],
        前序结果=item["inputs"],
    )
    if item["state"] == "waiting":
        event = runs.latest_events(db, key, revision + 1).fetchone()
        if not event or event[4] != revision or event[1] not in ("fail", "wait"):
            return dict(context=STALE)
        data["失败原因" if event[1] == "fail" else "等待原因"] = event[2]
    else:
        data["状态"] = "进行中"
    body = json.dumps(data, ensure_ascii=False)
    if SECRET.search(body) or PRIVATE.search(body):
        return dict(context="交接内容可能含敏感信息，请在工作台本机查看。")
    context = HEADER + "\n流程交接仅供查看，不自动推进步骤。\n" + body
    if size(context) > budget:
        return dict(context="交接内容超过当前预算，未注入。请在工作台查看或调整预算后重新预览。")
    return dict(
        command=f"流程交接 {key} v{revision}", context=context, used=size(context), budget=budget
    )


def suggestions(db: Connection, title: str, failed: bool, day: str | None = None) -> str:
    """Return choices only. Never disclose step content on a name match."""
    empty = "没有匹配的未结束流程，请在工作台查看。"
    if not db.execute("select 1 from sqlite_master where type='table' and name='runs'").fetchone():
        return empty
    label = title.strip()
    if not label:
        return empty
    states = ("failed",) if failed else ("active", "waiting")
    choices = []
    for state in states:
        for row in flows.search_runs(db, label, state, day=day)["rows"]:
            name = row["name"]
            if (
                SECRET.search(name)
                or PRIVATE.search(name)
                or label.casefold() not in name.casefold()
            ):
                continue
            choices.append(
                (
                    row["updated"],
                    f"{json.dumps(name[:30], ensure_ascii=False)} · 流程交接 {row['id']} v{row['revision']}",
                )
            )
    if not choices:
        return empty
    lines = ["以下是本机流程候选。请用户核对项目后单独发送交接指令，勿自动执行。"]
    for _, line in sorted(choices, reverse=True)[:4]:
        if size("\n".join([*lines, line])) <= 950:
            lines.append(line)
    return "\n".join(lines)
