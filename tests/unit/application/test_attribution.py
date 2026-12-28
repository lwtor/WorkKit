"""Local project attribution never reads model output as evidence."""

import json

import pytest

from workkit_app.application import projects, sessions
from workkit_app.diagnostics import ValidationError


def test_session_assignment_and_isolation(db, workspace):
    parent = workspace / "code"
    scratch = workspace / "chat"
    scratch.mkdir()
    a, b = parent / "Alpha", parent / "Beta"
    for folder in (a, b):
        (folder / ".git").mkdir(parents=True)
    (workspace / ".codex-global-state.json").write_text(
        json.dumps(
            {"local-projects": {"one": {"name": "Work", "rootPaths": [str(parent), str(a)]}}}
        )
    )
    log = workspace / "sessions/2026/12/27"
    log.mkdir(parents=True)

    def record(sid, paths, ancestor=None, failed=False):
        rows = [
            dict(
                type="session_meta",
                payload=dict(id=sid, cwd=str(scratch), parent_thread_id=ancestor),
            )
        ]
        for folder in paths:
            item = dict(
                type="CommandExecution",
                cwd=folder.as_uri(),
                command=["git", "status"],
                exit_code=int(failed),
                aggregated_output=str(b),
            )
            rows.append(dict(type="event_msg", payload=dict(type="item_completed", item=item)))
        f = log / (sid + ".jsonl")
        f.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf8")
        return sessions.digest(str(f))

    main = record("main", [a, a])
    child = record("child", [], "main")
    ambiguous = record("multi", [a, b])
    failed = record("failed", [a, a], failed=True)
    rows, ps = projects.workspace_index(db, workspace)
    by_key = {r["key"]: r for r in rows}
    one, two = sessions.directory_id(a), sessions.directory_id(b)
    assert {r["scope"] for r in ps} == {one, two}
    assert by_key[main]["scope"] == by_key[child]["scope"] == one
    assert not by_key[ambiguous]["assigned"] and not by_key[failed]["assigned"]
    assert str(workspace) not in str(rows)
    projects.refresh_bindings(db, workspace)
    assert sessions.session_scope(db, str(scratch), "main") == one
    projects.assign(db, workspace, dict(key=main, scope=two))
    assert sessions.session_scope(db, str(scratch), "main") == two
    assert sessions.session_scope(db, str(scratch), "child") == two
    assert projects.resolve_session(db, workspace, main, str(scratch)) == two
    projects.assign(db, workspace, dict(key=main, scope=""))
    assert sessions.session_scope(db, str(scratch), "main") not in (one, two)
    projects.assign(db, workspace, dict(key=main, scope="auto"))
    assert sessions.session_scope(db, str(scratch), "main") == one
    with pytest.raises(ValidationError):
        projects.assign(db, workspace, dict(key=main, scope="unknown"))
