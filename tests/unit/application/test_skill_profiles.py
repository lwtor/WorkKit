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
