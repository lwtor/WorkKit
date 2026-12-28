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


def test_project_cards(db, workspace):
    folder = workspace / "code"
    for name in ("sample", "sample-release", "empty", "empty-release"):
        (folder / name / ".git").mkdir(parents=True)
    (folder / "sample" / "README.md").write_text(
        "# Sample\n\nAndroid 开发调试工具，检查模块依赖。", encoding="utf8"
    )
    release = folder / "sample-release"
    (release / "README.md").write_text(
        "# Sample 安装\n\nSample installation guide", encoding="utf8"
    )
    (release / "install.sh").touch()
    (folder / "empty" / "README.md").write_text("password: private data", encoding="utf8")
    (workspace / ".codex-global-state.json").write_text(
        json.dumps({"local-projects": {"x": {"name": "box", "rootPaths": [str(folder)]}}})
    )

    def cards():
        return {p["name"]: p for p in projects.workspace_index(db, workspace)[1]}

    rows = cards()
    assert rows["sample"]["release"] == "sample-release"
    assert rows["sample-release"]["kind"] == "release"
    assert rows["empty-release"]["kind"] == "candidate"
    assert not rows["empty"]["summary"]
    scope = rows["sample"]["scope"]
    for field, value in [("mode", "hidden"), ("summary", "测试项目简介")]:
        projects.update_card(db, workspace, dict(scope=scope, field=field, value=value))
    assert cards()["sample"]["summary"] == "测试项目简介"
    assert cards()["sample"]["kind"] == "hidden"
    for field in ("mode", "summary"):
        projects.update_card(db, workspace, dict(scope=scope, field=field, value=""))
    assert cards()["sample"]["source"] == "README.md"
    assert cards()["sample"]["kind"] == "candidate"
