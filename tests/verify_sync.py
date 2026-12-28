"""Simulate Windows/macOS stores. --live uses only synthetic objects, then tombstones them."""

import sys
import tempfile
import uuid
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from workkit_app.application import sync as z
from workkit_app.application.sync import wk


class Fake:
    id = "test"

    def __init__(self, key):
        self.blob = z.encode([], key, self.id)
        self.rev = 1

    def read(self):
        return self.rev, self.blob

    def put(self, sha, blob):
        if sha != self.rev:
            raise FileExistsError
        self.rev += 1
        self.blob = blob


def go(live):
    if live:
        primary = wk.open_db()
        remote = z.Remote(z.cfg(primary, "vault"), z.cfg(primary, "rid"))
        key = Fernet(z.keyring.get_password(*z.identity(remote)).encode())
        primary.close()
    else:
        key = Fernet(Fernet.generate_key())
        remote = Fake(key)
    with tempfile.TemporaryDirectory() as root:

        def device(osname):
            wk.HOME = Path(root) / osname
            db = wk.open_db()
            with db:
                z.setcfg(db, "vault", "fixture")
                z.setcfg(db, "rid", remote.id)
            return db

        a, b = device("win"), device("mac")
        name = "demo" + uuid.uuid4().hex[:7]

        def send(db, p):
            d = dict(
                hook_event_name="UserPromptSubmit", session_id="fixture", prompt=p, cwd=str(db is a)
            )
            return wk.handle(db, d).get("hookSpecificOutput", {}).get("additionalContext", "")

        def push(db):
            z.sync(db, remote, key)

        def edit(db, v):
            assert "已登记" in send(db, "共享交接 " + name + "：" + v)

        push(a)
        push(b)
        send(a, "以后月报加入PRIVATE_LOCAL_ONLY")
        assert not send(a, "共享交接 sensitive：密码abc").startswith("WorkKit 已登记")
        edit(a, "WIN_FIRST")
        push(a)
        push(b)
        assert "WIN_FIRST" in send(b, "恢复上次任务 " + name)
        assert "PRIVATE_LOCAL_ONLY" not in str(z.decode(remote.read()[1], key, remote.id))
        assert b"WIN_FIRST" not in remote.read()[1]
        edit(b, "MAC_FIX")
        if not live:
            edit(a, "WIN_OFFLINE")
            push(a)
            push(b)
            push(a)
            assert "共享冲突" in send(a, "恢复上次任务 " + name)
            edit(b, "MAC_RESOLVED")
        push(b)
        push(a)
        assert ("MAC_FIX" if live else "MAC_RESOLVED") in send(a, "继续 " + name)
        try:
            z.decode(remote.read()[1], Fernet(Fernet.generate_key()), remote.id)
        except InvalidToken:
            pass
        else:
            raise AssertionError("Wrong key")
        send(a, "取消共享 " + name)
        push(a)
        push(b)
        assert wk.heads(b, name)[0]["kind"] == "取消共享"
        assert "WIN_FIRST" not in send(b, "继续 " + name)
        assert a.execute("select count(*) from sync_events where sent=0").fetchone()[0] == 0
        a.close()
        b.close()
        print(
            "live" if live else "local",
            "PASS: two stores, isolation, encryption, reverse edit, delete",
        )


def verify_silent_workers():
    import subprocess
    from unittest.mock import patch

    from workkit_app.infrastructure import (
        git_source,
        github,
        repository_identity,
        repository_scan,
    )
    from workkit_app.interfaces import dashboard

    expected = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    ok = subprocess.CompletedProcess([], 0, b"{}", b"")
    retry = subprocess.CompletedProcess([], 1, b"", b"network unavailable")
    with (
        patch.object(github.shutil, "which", return_value="gh"),
        patch.object(github.time, "sleep"),
        patch.object(subprocess, "run", side_effect=[retry, ok, ok, ok, ok]) as run,
    ):
        github.gh("repos/test/example")
        github.gh("repos/test/example/contents/demo", "-X", "PUT", body={})
        z.upgrade.health(Path("."))
        dashboard.job_worker("sync")
        assert dashboard.JOB["ok"] and run.call_count == 5
        assert all(call.kwargs.get("creationflags", 0) == expected for call in run.call_args_list)
    with patch.object(subprocess, "run", return_value=ok) as run:
        repository_identity.repository_key(".")
        repository_scan.git(Path("."), "status")
        try:
            git_source.extract(".", "demo", Path("."), 100)
        except ValueError:
            pass
        assert run.call_count == 5
        assert all(call.kwargs.get("creationflags", 0) == expected for call in run.call_args_list)
    print("PASS no console: GitHub read/retry/write, update self-test, dashboard worker")


def verify_repo_key():
    from unittest.mock import patch

    class Store:
        id = "test"
        path = z.FILE

        def __init__(self):
            self.files = {}

        def select_file(self, name):
            self.path = name

        def read(self):
            if self.path not in self.files:
                raise FileNotFoundError
            return "sha", self.files[self.path]

        def put(self, sha, blob):
            assert sha is None and self.path not in self.files
            self.files[self.path] = blob

    remote = Store()
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(wk, "HOME", Path(tmp)),
        patch.object(z, "Remote", return_value=remote),
        patch.object(z, "identity", return_value=("test", "test")),
        patch.object(z, "keyring") as ring,
    ):
        cache = {}
        ring.get_password.side_effect = lambda s, u: cache.get(u)
        ring.set_password.side_effect = lambda s, u, k: cache.update({u: k})
        a = wk.open_db()
        z.connect(a, "test/test", "create")
        a.close()
        raw = remote.files[z.KEY_FILE]
        cache.clear()
        wk.HOME = Path(tmp) / "second"
        wk.HOME.mkdir()
        b = wk.open_db()
        z.connect(b, "test/test", "join")
        assert cache["test"].encode() == raw
        del remote.files[z.KEY_FILE]
        try:
            z.tick(b)
        except RuntimeError:
            assert z.KEY_FILE not in remote.files
        else:
            raise AssertionError("Missing key accepted")
        z.publish_key(remote)
        assert remote.files[z.KEY_FILE] == raw
        remote.files[z.KEY_FILE] = Fernet.generate_key()
        before = remote.files.copy()
        try:
            z.tick(b)
        except InvalidToken:
            assert remote.files == before and cache["test"].encode() == raw
        else:
            raise AssertionError("Mismatched key accepted")
        b.close()
    print("PASS repository key create, join, missing, publish and mismatch")


if __name__ == "__main__":
    verify_repo_key()
    verify_silent_workers()
    go("--live" in sys.argv)
