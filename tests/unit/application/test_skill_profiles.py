import pytest

from workkit_app.application.skill_profiles import profiles, record
from workkit_app.diagnostics import RevisionConflict, ValidationError


def test_profiles(db):
    key = "Codex/demo"
    edit = dict(
        op="skill-profile", revision=0, tags="工具，工具、文档", category="办公", favorite=True
    )
    with db:
        record(db, key, edit)
    assert profiles(db)[key]["tags"] == ["工具", "文档"]
    with pytest.raises(RevisionConflict), db:
        record(db, key, edit)
    with db:
        record(db, key, dict(op="skill-use", revision=1))
    item = profiles(db)[key]
    assert item["uses"] == 1 and item["lastUsed"] and item["favorite"]
    with pytest.raises(ValidationError), db:
        record(db, "Agents/demo", dict(edit, category="a" * 25))
    assert "Agents/demo" not in profiles(db)


def test_static_check(workspace, monkeypatch):
    from workkit_app.application.skill_profiles import inspect_environment

    folder = workspace / "demo"
    folder.mkdir()
    skill = folder / "SKILL.md"
    skill.write_text(
        "---\nname: demo\ndescription: demo\n---\n`python3 scripts/test.py`\n[doc](missing.md)\n`node run`\n`custom-tool run`"
    )
    monkeypatch.setattr("shutil.which", lambda cmd: "/bin/node" if cmd == "node" else None)
    result = inspect_environment(skill)
    assert result["tools"] == [
        dict(name="node", available=True),
        dict(name="python3", available=False),
    ]
    assert str(workspace) not in str(result)
    assert result["warnings"] == [dict(code="missing-resource", line=6)]


def test_bulk_favorites_are_atomic(db):
    from workkit_app.application.skill_profiles import bulk_favorite

    names = {"Codex/a", "Codex/b"}
    with pytest.raises(RevisionConflict), db:
        bulk_favorite(db, names, dict(selected={"Codex/a": 0, "Codex/b": 1}, favorite=True))
    assert profiles(db) == {}
    with db:
        bulk_favorite(db, names, dict(selected=dict.fromkeys(names, 0), favorite=True))
    assert all(profiles(db)[k]["favorite"] for k in names)
