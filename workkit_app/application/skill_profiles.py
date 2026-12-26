"""Local organization of discovered skills, independent of their source files."""

import json
import re
import sqlite3
import time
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
