"""Audit, retire and restore local project knowledge without deleting its evidence."""

import json
import re
import time
from difflib import SequenceMatcher
from sqlite3 import Connection
from typing import Any

from workkit_app.diagnostics import ValidationError
from workkit_app.domain.distill import REQUIREMENT_LABEL, evidence_label
from workkit_app.domain.identity import digest
from workkit_app.domain.privacy import PRIVATE, SECRET
from workkit_app.infrastructure.persistence.memory_repository import pin_knowledge


def revision(ref: int, body: str, active: int, seq: int) -> str:
    return digest(json.dumps([ref, body, active, seq]))[:24]


def entries(db: Connection, scope: str) -> list[dict[str, Any]]:
    rows = db.execute(
        """select e.id,e.body,e.sid,k.active,k.modified,k.seq from events e join knowledge_status k on k.ref=e.id
        where e.scope=? and e.kind='项目知识' order by k.modified desc,e.id desc limit 200""",
        (scope,),
    )
    items = []
    for ref, body, sid, active, modified, seq in rows:
        evidence = [
            dict(source=key, origin=origin, at=at)
            for key, origin, at in db.execute(
                "select source,origin,observed from note_sources where ref=? order by observed desc limit 10",
                (ref,),
            )
        ]
        versions = [
            dict(version=n, body=text, at=at)
            for n, text, at in db.execute(
                "select version,body,replaced from knowledge_history where ref=? order by version desc limit 15",
                (ref,),
            )
        ]
        last_change = versions[0]["at"] if versions else None
        for entry in evidence:
            entry["period"] = (
                "早于当前版本"
                if last_change and entry["at"] < last_change
                else "与版本切换同秒，归属待核对"
                if last_change and entry["at"] == last_change
                else "版本切换后"
                if last_change
                else ""
            )
        origin = (
            "AI 后台整理"
            if body.startswith("需求与决策·会话整理：")
            and any(e["origin"] == "AI 整理" for e in evidence)
            else "手动维护"
            if not sid.startswith("auto:")
            else evidence[0]["origin"]
            if evidence
            else "自动提炼"
        )
        items.append(
            dict(
                id=ref,
                body=body,
                active=bool(active),
                at=modified,
                version=seq,
                rev=revision(ref, body, active, seq),
                origin=origin,
                evidence_label=evidence_label(body),
                sources=evidence,
                history=versions,
                stale=bool(modified and time.time() - modified > 90 * 86400),
                similar=[],
            )
        )
    # Suggest comparisons only; similar topics can represent opposite rules.
    texts = {
        x["id"]: re.sub(r"[，。！？、\s]", "", x["body"].partition("：")[2][:240])
        for x in items
        if x["active"] and x["evidence_label"] == REQUIREMENT_LABEL
    }
    for idx, r in enumerate(items):
        if not r["active"]:
            continue
        title = r["body"].split("：")[0].split("·")[-1][:64].casefold()
        for other in items[:idx]:
            if not other["active"]:
                continue
            candidate = other["body"].split("：")[0].split("·")[-1][:64].casefold()
            left, right = texts.get(r["id"], ""), texts.get(other["id"], "")
            close = False
            if min(len(left), len(right)) >= 16:
                match = SequenceMatcher(None, left, right)
                close = match.quick_ratio() >= 0.8 and match.ratio() >= 0.8
            if close or (
                title
                and title != "会话整理"
                and candidate != "会话整理"
                and SequenceMatcher(None, title, candidate).ratio() >= 0.76
            ):
                r["similar"].append(other["id"])
                other["similar"].append(r["id"])
    return items


def change(db: Connection, d: dict[str, Any]) -> dict[str, bool]:
    ref = d.get("id")
    if type(ref) is not int or not isinstance(d.get("scope"), str):
        raise ValidationError("请选择知识条目")
    with db:
        db.execute("begin immediate")
        row = db.execute(
            """select e.body,k.active,k.seq from events e join knowledge_status k on e.id=k.ref
                where e.scope=? and e.id=? and e.kind='项目知识'""",
            (d["scope"], ref),
        ).fetchone()
        if not row or revision(ref, *row) != d.get("rev"):
            raise ValidationError("知识已变化，请刷新后再操作")
        if d.get("action") in ("retire", "resume"):
            db.execute(
                "update knowledge_status set active=?,seq=seq+1,modified=? where ref=?",
                (int(d["action"] == "resume"), int(time.time()), ref),
            )
        elif d.get("action") == "restore" and type(d.get("version")) is int:
            old = db.execute(
                "select body from knowledge_history where ref=? and version=?", (ref, d["version"])
            ).fetchone()
            if not old or PRIVATE.search(old[0]) or SECRET.search(old[0]):
                raise ValidationError("该历史版本不可用")
            db.execute("update events set body=? where id=?", (old[0], ref))
            pin_knowledge(db, ref)
        else:
            raise ValidationError("无法识别操作")
    return dict(ok=True)
