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
print("PASS kit")
