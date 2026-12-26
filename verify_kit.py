from pathlib import Path
from tempfile import TemporaryDirectory
import kit

GOOD = "---\nname: review\ndescription: 检查改动\n---\nRead the diff."

with TemporaryDirectory() as tmp:
    root = Path(tmp)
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
    (bad / "SKILL.md").write_bytes(b"x"*65537)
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
        dest.write_text("local")
        assert preview()["status"] == "conflict"
        (skill / "asset").touch()
        assert preview()["status"] == "blocked"
        (skill / "asset").unlink()
print("PASS kit")
