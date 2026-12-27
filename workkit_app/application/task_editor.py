"""Explicit dashboard task creation for discovered project directories."""

import re
import time
from pathlib import Path
from sqlite3 import Connection

from workkit_app.application import history, projects, sessions
from workkit_app.diagnostics import ValidationError
from workkit_app.infrastructure.persistence import task_repository as tasks


def field(value: object, label: str, limit: int) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value.strip()) <= limit
        or any(ord(c) < 32 for c in value)
    ):
        raise ValidationError(f"{label}需为 1 至 {limit} 字的单行文字")
    if sessions.SECRET.search(value) or sessions.PRIVATE.search(value):
        raise ValidationError(f"{label}可能包含敏感信息，请检查")
    return value.strip()


def create(db: Connection, home: Path, request: dict[str, object]) -> dict[str, str]:
    title = field(request.get("title"), "任务名", 40)
    step = field(request.get("step"), "下一步", 300)
    nonce = request.get("nonce")
    if not isinstance(nonce, str) or not re.fullmatch("[0-9a-f]{32}", nonce):
        raise ValidationError("请重新打开新建任务窗口")
    with db:
        db.execute("begin immediate")
        group = request.get("group")
        if isinstance(group, str) and group.startswith("project-"):
            scope = group.removeprefix("project-")
            if not projects.known_scope(db, home, scope):
                raise ValidationError("项目已移除，请刷新后重新选择")
        else:
            for meta, _, cwd in history.discover(home):
                if meta["group"] == group:
                    scope = sessions.project_scope(db, cwd)
                    break
            else:
                raise ValidationError("找不到该目录，请刷新后重新选择")
        if scope != request.get("scope"):
            raise ValidationError("项目已重新关联，请刷新后重新选择")
        task = sessions.digest("dashboard:" + scope + nonce)[:32]
        existing = tasks.title(db, scope, task).fetchone()
        if not existing:
            tasks.ensure(db, scope, task)
            tasks.set_title(db, scope, task, title)
            sessions.save(db, scope, task, "下一步", step)
            tasks.touch(db, scope, task, time.time_ns())
        elif (
            existing[0] != title
            or next(iter(tasks.notes(db, scope, task, "下一步")), (None, None))[1] != step
        ):
            raise ValidationError("该请求已保存，请重新打开新建任务窗口")
    return dict(scope=scope, task=task)


def change(db: Connection, request: dict[str, object]) -> dict[str, bool]:
    scope, task = request.get("scope"), request.get("task")
    action = request.get("action")
    if (
        not isinstance(scope, str)
        or not isinstance(task, str)
        or action not in ("archive", "reopen", "note")
    ):
        raise ValidationError("无效的任务操作")
    with db:
        db.execute("begin immediate")
        version = tasks.revision(db, scope, task)
        if not version or version != request.get("revision"):
            raise ValidationError("任务已更新，请重新打开详情再操作")
        active = bool(tasks.active(db, scope, task).fetchone())
        if active == (action == "reopen"):
            raise ValidationError("请核对任务归档状态")
        if action == "note":
            kind = request.get("kind")
            if not isinstance(kind, str) or kind not in ("下一步", "进度", "约束", "决策", "待办"):
                raise ValidationError("无效的记录类型")
            sessions.save(db, scope, task, kind, field(request.get("note"), kind, 300))
            tasks.touch(db, scope, task, time.time_ns())
        else:
            tasks.set_archived(db, scope, task, action == "archive", time.time_ns())
            if action == "archive":
                tasks.unbind(db, task)
    return dict(ok=True)
