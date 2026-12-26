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


def test_catalog(source):
    from workkit_app.application.packages import import_folder, load
    from workkit_app.infrastructure.catalog import catalog, versions

    with catalog() as db:
        first = import_folder(db, source)
        assert first == import_folder(db, source)
        (source / "assets/icon.bin").write_bytes(b"new")
        second = import_folder(db, source)
        assert [r["revision"] for r in versions(db)] == [second["revision"], first["revision"]]
        assert load(db, "demo", first["revision"]).files["assets/icon.bin"] == b"\x00\xff"


@pytest.mark.parametrize("host,base", [("codex", ".agents"), ("claude", ".claude")])
def test_lifecycle(source, workspace, host, base):
    from workkit_app.application.distribution import deploy
    from workkit_app.application.packages import import_folder
    from workkit_app.infrastructure.catalog import catalog

    project = workspace / "my project"
    project.mkdir()
    target = project / base / "skills/demo/assets/icon.bin"

    def apply(rev):
        plan = deploy(db, project, host, "demo", rev)
        return deploy(db, project, host, "demo", rev, plan["confirm"])

    with catalog() as db:
        first = import_folder(db, source)["revision"]
        with pytest.raises(ValueError):
            deploy(db, project, host, "demo", first, "stale")
        assert not target.exists()
        apply(first)
        (source / "assets/icon.bin").write_bytes(b"new")
        second = import_folder(db, source)["revision"]
        assert apply(second)["changes"] == {"assets/icon.bin": "modified"}
        apply("previous")
        assert target.read_bytes() == b"\x00\xff"
        apply("off")
        assert not target.exists()
        apply("previous")
        target.write_bytes(b"local")
        with pytest.raises(ValueError, match="Local changes"):
            apply(second)
        assert target.read_bytes() == b"local"


def test_git_head_only(source, workspace):
    import subprocess

    from workkit_app.application.packages import LIMIT
    from workkit_app.infrastructure.git_source import extract

    for args in (
        ["init", "-q"],
        ["add", "demo"],
        [
            "-c",
            "user.name=test",
            "-c",
            "user.email=fixture@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "fixture",
        ],
    ):
        subprocess.run(["git", *args], cwd=source.parent, check=True)
    (source / "assets/icon.bin").write_bytes(b"uncommitted")
    folder, origin = extract(str(source.parent), "demo", workspace, LIMIT)
    assert (folder / "assets/icon.bin").read_bytes() == b"\x00\xff"
    assert "@" in origin


def test_cli(source, workspace):
    import json
    import subprocess
    import sys

    from workkit_app.paths import ROOT

    def run(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-I", "-S", "-B", str(ROOT / "kit.py"), "package", *args],
                cwd=workspace,
            )
        )

    rev = run("import", source)["revision"]
    assert run("list", "demo")[0]["revision"] == rev
    args = ("deploy", "demo", rev, workspace, "codex")
    token = run(*args)["confirm"]
    assert run(*args, "--confirm", token)["status"] == "installed"
    assert run("export", "demo", rev, workspace) == run("show", "demo", rev)


def test_diff(source):
    from workkit_app.application.packages import compare

    old = read_package(source)
    (source / "assets/icon.bin").write_bytes(b"changed")
    (source / "notes.txt").write_text("new")
    changes = compare(old, read_package(source))
    assert "binary" in changes[0]["preview"]
    assert "+new" in changes[1]["diff"]


def test_failure_preserves_old_install(source, workspace, monkeypatch):
    from pathlib import Path

    from workkit_app.application.distribution import deploy
    from workkit_app.application.packages import import_folder
    from workkit_app.infrastructure.catalog import catalog

    target = workspace / ".agents/skills/demo"
    original = Path.rename

    def fail(path, dest):
        if dest == target and path.parent.name.startswith(".workkit-stage-"):
            raise OSError("simulated lock")
        return original(path, dest)

    with catalog() as db:

        def install():
            args = (db, workspace, "codex", "demo", import_folder(db, source)["revision"])
            deploy(*args, deploy(*args)["confirm"])

        install()
        (source / "notes.txt").write_text("updated")
        monkeypatch.setattr(Path, "rename", fail)
        with pytest.raises(OSError, match="simulated"):
            install()
        assert (target / "assets/icon.bin").read_bytes() == b"\x00\xff"
        assert not (target / "notes.txt").exists()


def test_metadata_only(workspace, source):
    from workkit_app.application.packages import import_folder
    from workkit_app.infrastructure.catalog import catalog, recent_packages

    assert recent_packages(workspace) == []
    assert not (workspace / "packages.sqlite").exists()
    with catalog() as db:
        import_folder(db, source)
    (row,) = recent_packages(workspace)
    assert row["files"] == 2 and "origin" not in row and row["installs"] == 0
