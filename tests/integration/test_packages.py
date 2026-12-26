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


def test_catalog_integrity(source, workspace):
    from workkit_app.application.distribution import deploy
    from workkit_app.application.packages import import_folder, load
    from workkit_app.infrastructure.catalog import catalog

    with catalog() as db:
        rev = import_folder(db, source)["revision"]
        for revision in ("previous", "off", "bogus"):
            with pytest.raises(ValueError):
                deploy(db, workspace, "claude", "demo", revision)
        target = workspace / ".claude/skills/demo"
        target.mkdir(parents=True)
        with pytest.raises(ValueError, match="Unmanaged"):
            deploy(db, workspace, "claude", "demo", rev)
        db.execute("update contents set body=? where path='SKILL.md'", (b"tampered",))
        with pytest.raises(ValueError, match="integrity"):
            load(db, "demo", rev)


def test_cli_dispatch(workspace, source):
    from argparse import ArgumentParser

    from workkit_app.interfaces.package_cli import register, run

    parser = ArgumentParser()
    register(parser.add_subparsers())

    def command(*args):
        return run(parser.parse_args(["package", *map(str, args)]))

    rev = command("import", source)["revision"]
    assert command("list")[0]["revision"] == rev
    assert command("diff", "demo", rev, rev) == []
    assert command("export", "demo", rev, workspace) == command("show", "demo", rev)
    with pytest.raises(FileExistsError):
        command("export", "demo", rev, workspace)
    args = ("deploy", "demo", rev, workspace, "claude")
    token = command(*args)["confirm"]
    command(*args, "--confirm", token)
    assert command(*args, "--confirm", command(*args)["confirm"])["status"] == "unchanged"


def test_link_and_bad_name(source, workspace):
    from workkit_app.application.packages import validate_name

    for name in ("..", "a/b", "CON", "bad name"):
        with pytest.raises(ValueError):
            validate_name(name)
    try:
        (source / "loop").symlink_to(workspace, target_is_directory=True)
    except OSError:
        pytest.skip("Link creation unavailable")
    with pytest.raises(ValueError, match="Linked"):
        read_package(source)


def test_preview_changes(workspace, source):
    from workkit_app.application.packages import import_folder, preview_changes
    from workkit_app.infrastructure.catalog import catalog

    with catalog() as db:
        before = import_folder(db, source)["revision"]
        (source / "notes.txt").write_text("<b>example</b>")
        (source / "assets/icon.bin").write_bytes(b"\0new")
        after = import_folder(db, source)["revision"]
    image, text = preview_changes(workspace, "demo", before, after)
    assert "diff" not in image and "binary" in image["preview"]
    assert "+<b>example</b>" in text["diff"] and text["old"] == ""
    with pytest.raises(ValueError):
        preview_changes(workspace, "other", before, after)
