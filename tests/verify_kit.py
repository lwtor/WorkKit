from pathlib import Path
from tempfile import TemporaryDirectory

from workkit_app.application import sessions as wk
from workkit_app.application.skill_files import resource_status
from workkit_app.interfaces import cli as kit

GOOD = "---\nname: review\ndescription: 检查改动\n---\nRead the diff."

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    wk.HOME = root / ".state"
    skill = root / "review"
    skill.mkdir()
    source = skill / "SKILL.md"
    source.write_text(GOOD, encoding="utf8")
    assert not kit.audit(root)[0]["issues"]
    assert kit.audit(skill)[0]["name"] == "review"
    bad = root / "wrong"
    bad.mkdir()
    assert "unreadable" in kit.audit(root)[1]["issues"]
    (bad / "SKILL.md").write_text(GOOD, encoding="utf8")
    assert "directory-mismatch" in kit.audit(bad)[0]["issues"]
    (bad / "SKILL.md").write_bytes(b"x" * 65537)
    assert "too-large" in kit.audit(bad)[0]["issues"]
    project = root / "project"
    project.mkdir()
    for host, directory in kit.TARGETS.items():

        def preview():
            return kit.plan(skill, project, host)[0]

        dest = project / directory / "skills/review/SKILL.md"
        assert preview()["status"] == "create" and not dest.exists()
        dest.parent.mkdir(parents=True)
        dest.write_bytes(source.read_bytes())
        assert preview()["status"] == "unchanged"
        assert not preview()["managed"]
        dest.write_text("local")
        assert preview()["status"] == "conflict"
        (skill / "asset").touch()
        assert preview()["status"] == "blocked"
        (skill / "asset").unlink()
        assert kit.apply(skill, project, host)[0]["status"] == "conflict"
        assert dest.read_text() == "local"
        dest.unlink()
        assert kit.apply(skill, project, host)[0]["status"] == "created"
        assert kit.apply(skill, project, host)[0]["status"] == "unchanged"
        assert dest.read_bytes() == source.read_bytes()
        assert preview()["managed"] and preview()["revision"] == 1
        source.write_text(GOOD + " updated", encoding="utf8")
        assert preview()["status"] == "update-available"
        assert kit.apply(skill, project, host)[0]["issues"]
        dest.write_text("manual")
        assert preview()["issues"] == ["target-edited"]
        source.write_text(GOOD, encoding="utf8")
    import os

    if os.name != "nt":
        linked = root / "linked"
        linked.mkdir()
        (linked / ".agents").symlink_to(bad, target_is_directory=True)
        assert kit.apply(skill, linked, "codex")[0]["status"] == "blocked"
        assert not (bad / "skills").exists()
print("PASS kit")
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    wk.HOME = root / ".state"
    project = root / "project"
    project.mkdir()
    skill = root / "review"
    skill.mkdir()
    source = skill / "SKILL.md"
    source.write_text(GOOD, encoding="utf8")
    old = source.read_bytes()
    dest = Path(kit.apply(skill, project, "codex")[0]["destination"])
    source.write_text(GOOD + " v2", encoding="utf8")

    def change(rev, back=False):
        return kit.change_copy(skill, project, "codex", rev, back)

    def reject(rev, back):
        prior = dest.read_bytes()
        try:
            change(rev, back)
        except ValueError:
            assert dest.read_bytes() == prior
            return
        raise AssertionError("accepted invalid revision")

    reject(1, True)
    assert change(1)["revision"] == 2 and dest.read_bytes() == source.read_bytes()
    reject(1, True)
    assert change(2, True)["revision"] == 3 and dest.read_bytes() == old
    dest.write_text("local")
    reject(3, False)
    reject(3, True)
print("PASS managed revisions and rollback")
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    first = root / "review"
    second = root / "another"
    first.mkdir()
    second.mkdir()
    (first / "assets").mkdir()
    (first / "assets" / "foo.txt").write_text("secret contents")
    (first / "SKILL.md").write_text(
        GOOD
        + """
[guide](references/missing.md)
`assets/foo.txt`
[external](https://example.com/a)
[private](../private.txt)
[windows](C:/old/file.txt)
""",
        encoding="utf8",
    )
    (second / "SKILL.md").write_text(GOOD, encoding="utf8")
    report = list(kit.quality(root))
    assert "secret contents" not in str(report)
    codes = {w["code"] for w in report[1]["warnings"]}
    assert {
        "duplicate-name",
        "missing-resource",
        "local-dependency",
        "outside-skill",
        "nonportable-path",
    } <= codes
    assert not resource_status(first, "https://example.com")
    assert resource_status(first, "%2E%2E/file") == "outside-skill"
    if os.name != "nt":
        (first / "linked").symlink_to(second, target_is_directory=True)
        assert resource_status(first, "linked/SKILL.md") == "linked-resource"
print("PASS skill quality")
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    wk.HOME = root / "state"
    project = root / "project"
    skill = root / "review"
    skill.mkdir()
    (skill / "SKILL.md").write_text(GOOD, encoding="utf8")
    manual = project / ".claude" / "skills" / "review" / "SKILL.md"
    manual.parent.mkdir(parents=True)
    manual.write_text("manual")
    diff = kit.compare_hosts(skill, project)
    assert diff["counts"] == {"claude": {"conflict": 1}, "codex": {"create": 1}}
    assert diff["skills"][0]["hosts"]["claude"]["action"] == "review-local"
    assert not wk.HOME.exists() and not (project / ".agents").exists()
    assert manual.read_text() == "manual"
print("PASS host comparison")
