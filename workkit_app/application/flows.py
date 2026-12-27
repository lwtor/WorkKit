"""Local serial procedures. Input text is data, never shell code."""

import html
import json
import os
import time
import uuid
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from workkit_app.diagnostics import RevisionConflict
from workkit_app.domain.procedures import TRANSITIONS, check_text
from workkit_app.domain.procedures import validate as validate
from workkit_app.infrastructure.persistence import procedure_repository as runs

setup = runs.setup


def start(db: Connection, spec: dict[str, Any]) -> dict[str, Any]:
    validate(spec)
    key = uuid.uuid4().hex
    with db:
        runs.create(db, key, json.dumps(spec, ensure_ascii=False), int(time.time()))
    return show(db, key)


def show(db: Connection, key: str, history: bool = True) -> dict[str, Any]:
    row = runs.get(db, key).fetchone()
    if row is None:
        raise ValueError("Unknown run")
    raw, state, pos, rev, updated = row
    spec = json.loads(raw)
    steps = validate(spec)
    result = dict(
        id=key,
        name=spec["name"],
        state=state,
        completed=pos,
        total=len(steps),
        revision=rev,
        updated=updated,
        current=steps[pos]["text"] if state in ("active", "waiting") else None,
    )
    if result["current"]:
        result["step_id"] = steps[pos]["id"]
        result["needs"] = steps[pos]["needs"]
    if history:
        result["spec"] = spec
        result["history"] = [
            dict(revision=r, step=p + 1, action=a, note=n, time=t)
            for r, p, a, n, t in runs.history(db, key, rev)
        ]
    return result


def repeat(db: Connection, key: str) -> dict[str, Any]:
    row = runs.spec(db, key).fetchone()
    if row is None:
        raise ValueError("Unknown source run")
    return start(db, json.loads(row[0]))


def recent(db: Connection) -> list[dict[str, Any]]:
    return [show(db, key, False) for (key,) in runs.recent(db)]


def advance(db: Connection, key: str, revision: int, action: str, note: str) -> dict[str, Any]:
    check_text(note, 2000)
    with db:
        db.execute("begin immediate")
        item = show(db, key, False)
        if item["revision"] != revision:
            raise RevisionConflict("Stale revision, read flow show again")
        state = TRANSITIONS.get(item["state"], {}).get(action)
        if not state:
            raise ValueError("Action unavailable in current state")
        if action == "done":
            context(db, key)
        pos = item["completed"]
        stamp = int(time.time())
        runs.append_log(db, key, revision + 1, pos, action, note, stamp)
        pos += int(action == "done")
        if pos == item["total"]:
            state = "completed"
        runs.advance(db, state, pos, revision + 1, stamp, key)
        return show(db, key)


def parse_spec(raw: bytes) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        value = dict(pairs)
        if len(value) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return value

    if len(raw) > 262144:
        raise ValueError("Flow file exceeds 256 KiB")
    spec: dict[str, Any] = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    validate(spec)
    return spec


def load_spec(path: str | Path) -> dict[str, Any]:
    with open(path, "rb") as stream:
        return parse_spec(stream.read(262145))


def preview(path: str | Path) -> dict[str, Any]:
    spec = load_spec(path)
    return dict(name=spec["name"], rules=spec.get("rules", ""), steps=validate(spec))


def context(db: Connection, key: str) -> dict[str, Any]:
    item = show(db, key, False)
    if not item["current"]:
        raise ValueError("Run has ended")
    spec = json.loads(runs.spec(db, key).fetchone()[0])
    positions = {step["id"]: i for i, step in enumerate(validate(spec))}
    inputs = {}
    for name in item["needs"]:
        rows = runs.output(db, key, positions[name], item["revision"]).fetchall()
        if len(rows) != 1:
            raise ValueError("Missing or ambiguous output: " + name)
        inputs[name] = check_text(rows[0][0], 2000)
    return dict(item, rules=spec.get("rules", ""), inputs=inputs)


def export_run(db: Connection, key: str, path: str) -> dict[str, Any]:
    """Export local data only on request. Keep all user content in escaped preformatted blocks."""
    item = show(db, key)
    if not path.lower().endswith(".md"):
        raise ValueError("Expected a new .md file")

    def block(value: str) -> str:
        return "\n<pre>" + html.escape(value) + "</pre>\n"

    labels = {
        "done": "已完成",
        "wait": "等待",
        "fail": "步骤失败",
        "resume": "恢复",
        "cancel": "取消",
    }
    spec = item["spec"]
    content = [
        "# WorkKit 流程交接",
        block(item["name"]),
        f"编号 `{item['id']}` · 版本 {item['revision']} · {item['state']}",
        f"已完成 {item['completed']}/{item['total']} 步",
        "",
        "## 必读规则",
        block(spec.get("rules", "无")),
        "## 步骤",
    ]
    for index, step in enumerate(validate(spec), 1):
        flag = "x" if index <= item["completed"] else " "
        content.extend([f"- [{flag}] {index}. `{step['id']}`", block(step["text"])])
    content.append("## 操作记录")
    for entry in item["history"]:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(entry["time"]))
        content.append(f"### 第 {entry['step']} 步 · {labels[entry['action']]} · {stamp}")
        note = entry["note"]
        if len(note) > 240:
            content.extend(
                ["", "<details><summary>展开完整说明</summary>", block(note), "</details>", ""]
            )
        else:
            content.append(block(note))
    with open(
        path, "x", encoding="utf8", opener=lambda name, flags: os.open(name, flags, 0o600)
    ) as stream:
        stream.write("\n".join(content))
    return dict(id=key, revision=item["revision"], exported=True)


def overview(db: Connection) -> dict[str, list[dict[str, Any]]]:
    setup(db)
    groups = {}
    for name, states in (("open", ("active", "waiting")), ("closed", ("completed", "cancelled"))):
        items = []
        for (key,) in runs.by_states(db, states):
            item = show(db, key, False)
            last = runs.last_note(db, key, item["revision"]).fetchone()
            item["last"] = last[0] if last else ""
            items.append(item)
        groups[name] = items
    return groups


def templates(folder: str | Path) -> dict[str, dict[str, Any]]:
    import hashlib

    from workkit_app.infrastructure.files import linked

    root = Path(folder)
    if linked(root) or not root.is_dir():
        raise ValueError("Expected a trusted local template directory")
    entries = {}
    for file in sorted(root.iterdir()):
        if file.suffix.lower() != ".json" or file.name.startswith("."):
            continue
        if linked(file) or not file.is_file():
            raise ValueError("Only ordinary template files are allowed")
        spec = load_spec(file)
        name = spec["name"].strip()
        key = name.casefold()
        if key in entries:
            raise ValueError("Duplicate template name: " + name)
        body = json.dumps([str(file.resolve()), spec], sort_keys=True).encode()
        entries[key] = dict(
            name=name,
            path=str(file.resolve()),
            steps=len(spec["steps"]),
            token=hashlib.sha256(body).hexdigest(),
            spec=spec,
        )
    return entries


def insights(db: Connection, page: int = 1) -> dict[str, Any]:
    """Aggregate counts only. Keep different definitions with identical names apart."""
    import hashlib

    if type(page) is not int or not 1 <= page <= 100000:
        raise ValueError("Invalid report page")
    setup(db)

    def identity(raw: str) -> str:
        spec = json.loads(raw)
        normalized = [spec["name"], spec.get("rules", ""), validate(spec)]
        return hashlib.sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()

    db.create_function("flow_identity", 1, identity, deterministic=True)
    rows = runs.insights(db, (page - 1) * 10).fetchall()
    groups: dict[str, tuple[list[Any], list[tuple[int, int, int, int, int]]]] = {}
    for (
        code,
        total,
        completed,
        cancelled,
        waiting,
        active,
        last,
        sample,
        index,
        times,
        affected,
        failures,
        retries,
    ) in rows:
        values = groups.setdefault(
            code, ([total, completed, cancelled, waiting, active, last, sample], [])
        )
        if index is not None:
            values[1].append((index, times, affected, failures, retries))
    report = []
    for code, (stats, delays) in list(groups.items())[:10]:
        total, completed, cancelled, waiting, active, last, sample = stats
        spec = json.loads(runs.spec(db, sample).fetchone()[0])
        steps = validate(spec)
        hot = [dict(step=steps[i]["id"], events=n, runs=count) for i, n, count, _, _ in delays[:3]]
        report.append(
            dict(
                name=spec["name"],
                version=code[:10],
                total=total,
                completed=completed,
                cancelled=cancelled,
                waiting=waiting,
                active=active,
                last=last,
                waits=sum(n for _, n, _, _, _ in delays),
                failures=sum(f for _, _, _, f, _ in delays),
                retries=sum(r for _, _, _, _, r in delays),
                failure_steps=[
                    dict(step=steps[i]["id"], failures=f, retries=r)
                    for i, _, _, f, r in sorted(delays, key=lambda x: (-x[3], x[0]))[:3]
                    if f
                ],
                hotspots=hot,
            )
        )
    return dict(page=page, more=len(groups) > 10, groups=report)


def search_runs(
    db: Connection, query: str = "", state: str = "", page: int = 1, *, day: str | None = None
) -> dict[str, Any]:
    """Search the full run archive without exposing notes, steps or rules."""
    if (
        not isinstance(query, str)
        or len(query) > 100
        or type(page) is not int
        or not 1 <= page <= 100000
    ):
        raise ValueError("Invalid flow query or page")
    if state not in ("", "active", "waiting", "failed", "completed", "cancelled"):
        raise ValueError("Invalid flow status")
    setup(db)
    db.create_function(
        "flow_name", 1, lambda raw: json.loads(raw)["name"].casefold(), deterministic=True
    )
    rows = runs.search(db, query.strip().casefold(), state, (page - 1) * 15, day).fetchall()
    items = []
    for key, raw, status, pos, rev, stamp, action in rows[:15]:
        spec = json.loads(raw)
        items.append(
            dict(
                id=key,
                name=spec["name"],
                state=status,
                failed=status == "waiting" and action == "fail",
                completed=pos,
                total=len(spec["steps"]),
                revision=rev,
                updated=stamp,
            )
        )
    return dict(page=page, more=len(rows) > 15, rows=items)


def gate(
    db: Connection, key: str, revision: int, dependency: str, expected: str, apply: bool = False
) -> dict[str, Any]:
    """Evaluate one explicit equality check. The normal revision guard protects writes."""
    check_text(expected, 2000)
    item = context(db, key)
    if item["revision"] != revision:
        raise RevisionConflict("Stale revision, read flow show again")
    if item["state"] != "active" or dependency not in item["inputs"]:
        raise ValueError("Choose a declared input of the active step")
    passed = item["inputs"][dependency] == expected
    action = "done" if passed else "wait"
    if apply:
        note = "条件检查通过" if passed else "条件不满足，请人工核对"
        item = advance(db, key, revision, action, note)
    return dict(
        id=key, revision=item["revision"], state=item["state"], action=action, applied=apply
    )
