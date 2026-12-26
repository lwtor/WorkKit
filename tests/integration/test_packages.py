import pytest

from workkit_app.application.packages import read_package


@pytest.fixture
def source(workspace):
    root = workspace / "source" / "demo"
    (root / "assets").mkdir(parents=True)
    (root / "SKILL.md").write_text(
        "---\nname: demo\ndescription: example\n---\n[image](assets/icon.bin)"
    )
    (root / "assets/icon.bin").write_bytes(b"\x00\xff")
    return root


def test_roundtrip(source, workspace):
    package = read_package(source)
    package.write(workspace / "demo")
    assert read_package(workspace / "demo") == package
    (source / "assets/icon.bin").unlink()
    (source / "assets").rmdir()
    with pytest.raises(ValueError, match="missing-resource"):
        read_package(source)


@pytest.mark.parametrize("filename", [".env", "key.txt"])
def test_unsafe(source, filename):
    (source / filename).write_bytes(b"-----BEGIN PRIVATE KEY-----")
    with pytest.raises(ValueError):
        read_package(source)
