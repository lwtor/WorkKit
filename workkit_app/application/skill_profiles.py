"""Local organization of discovered skills, independent of their source files."""

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from workkit_app.diagnostics import RevisionConflict, ValidationError


def profiles(db: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    return {
        key: dict(
            category=category,
            tags=json.loads(tags),
            favorite=bool(favorite),
            uses=uses,
            lastUsed=last,
            revision=revision,
        )
        for key, category, tags, favorite, uses, last, revision in db.execute(
            "select key,category,tags,favorite,uses,last_used,revision from skill_profiles"
        )
    }


def record(db: sqlite3.Connection, key: str, d: dict[str, Any]) -> None:
    rev = d.get("revision")
    db.execute("begin immediate")
    db.execute("insert or ignore into skill_profiles(key) values(?)", (key,))
    if type(rev) is not int or db.execute(
        "select revision from skill_profiles where key=?", (key,)
    ).fetchone() != (rev,):
        raise RevisionConflict("技能资料已变化，请刷新")
    if d["op"] == "skill-use":
        db.execute(
            "update skill_profiles set uses=uses+1,last_used=?,revision=revision+1 where key=?",
            (int(time.time()), key),
        )
        return
    category = d.get("category")
    tags = d.get("tags")
    favorite = d.get("favorite")
    if (
        not isinstance(category, str)
        or not isinstance(tags, str)
        or type(favorite) is not bool
        or len(tags) > 256
        or len(category) > 24
    ):
        raise ValidationError("请检查分类和标签长度")
    labels = (
        list(dict.fromkeys(re.split(r"[,，、\s]+", tags.strip(" ,，、\t\n"))))
        if tags.strip(" ,，、\t\n")
        else []
    )
    if len(labels) > 10 or any(len(label) > 24 for label in labels):
        raise ValidationError("最多 10 个标签，每个不超过 24 字")
    db.execute(
        "update skill_profiles set category=?,tags=?,favorite=?,revision=revision+1 where key=?",
        (category.strip(), json.dumps(labels), int(favorite), key),
    )


def inspect_environment(path: Path) -> dict[str, Any]:
    """Static, best-effort checks. Never execute commands from a skill."""
    import shutil

    from workkit_app.application.skill_files import quality

    if path.name != "SKILL.md" or not path.is_file():
        raise ValidationError("技能已移除，请刷新")
    row = next(quality(path.parent))
    tools = []
    if not {"too-large", "unreadable"}.intersection(row["issues"]):
        with path.open(encoding="utf-8-sig") as stream:
            text = stream.read(65536)
        commands = re.findall(
            r"(?m)(?:^\s*|\x60|\$ )(python3?|node|npm|npx|git|ffmpeg|uv|bash|ruby|deno|pnpm)(?=\s|\x60|$)",
            text,
        )
        tools = [
            dict(name=name, available=shutil.which(name) is not None)
            for name in sorted(set(commands))
        ]
    return dict(
        issues=row["issues"], warnings=row["warnings"], count=row["warning_count"], tools=tools
    )


def bulk_favorite(db: sqlite3.Connection, available: set[str], d: dict[str, Any]) -> None:
    selected = d.get("selected")
    favorite = d.get("favorite")
    if (
        not isinstance(selected, dict)
        or not 1 <= len(selected) <= 100
        or type(favorite) is not bool
    ):
        raise ValidationError("请选取 1 至 100 个技能")
    db.execute("begin immediate")
    for key, rev in selected.items():
        if key not in available or type(rev) is not int:
            raise ValidationError("技能已变化，请刷新")
        db.execute("insert or ignore into skill_profiles(key) values(?)", (key,))
        if (
            db.execute(
                "update skill_profiles set favorite=?,revision=revision+1 where key=? and revision=?",
                (int(favorite), key, rev),
            ).rowcount
            != 1
        ):
            raise RevisionConflict("技能资料已变化，整批未保存")
