import pytest

from workkit_app.application import projects
from workkit_app.diagnostics import ValidationError


def test_labels_do_not_change_scope(db, workspace):
    db.executemany("insert into projects values(?,?)", [("root", "one"), ("other", "two")])
    db.commit()
    req = dict(scope="one", label="工作台", previous="")
    projects.set_label(db, workspace, req)
    assert (
        dict(scope="one", name="工作台", custom="工作台")
        in projects.workspace_index(db, workspace)[1]
    )
    assert db.execute("select alias from projects where scope='one'").fetchone() == ("root",)
    with pytest.raises(ValidationError):
        projects.set_label(db, workspace, req)
    for bad in ("other", "全局", "a\nb", "密码", "a" * 41):
        with pytest.raises(ValidationError):
            projects.set_label(db, workspace, req | dict(label=bad, previous="工作台"))
    projects.set_label(db, workspace, req | dict(label="", previous="工作台"))
    assert dict(scope="one", name="root") in projects.workspace_index(db, workspace)[1]


def test_repository_history_keeps_workspaces_private(db, workspace):
    import json

    folder = workspace / "sessions/2026/12/27"
    folder.mkdir(parents=True)

    def record(name, cwd, remote=None):
        cwd.mkdir(exist_ok=True, parents=True)
        payload = dict(cwd=str(cwd), git={"repository_url": remote})
        (folder / f"{name}.jsonl").write_text(
            json.dumps(dict(type="session_meta", payload=payload))
        )

    root = workspace / "main"
    (root / ".git").mkdir(parents=True)
    record("one", root, "https://name:private@github.com/org/demo.git")
    record("two", root / "docs")
    record("three", workspace / "copy", "git@github.com:org/demo.git")
    record("four", workspace / "fork", "git@github.com:other/demo.git")
    rows, _ = projects.workspace_index(db, workspace)
    assert "private" not in str(rows)
    by_name = {r["project"]: r for r in rows}
    assert len({r["scope"] for r in rows}) == 4
    assert (
        by_name["main"]["repository"]
        == by_name["docs"]["repository"]
        == by_name["copy"]["repository"]
    )
    assert by_name["fork"]["repository"] != by_name["main"]["repository"]
    record("five", root, "https://example.com/x/y")
    rows, _ = projects.workspace_index(db, workspace)
    assert "repository" not in next(r for r in rows if r["project"] == "docs")
