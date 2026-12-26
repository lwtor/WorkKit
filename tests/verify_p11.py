"""Portable sync, Codex routing, encrypted GitHub round trip and upgrade regression."""

import base64
import contextlib
import io
import json
import sys
import tempfile
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from workkit_app.application import sync as z
from workkit_app.application.sync import capabilities as c
from workkit_app.application.sync import upgrade as u
from workkit_app.application.sync import wk


class Fake:
    id = "test"
    rev = 0

    def read(self):
        if not self.rev:
            raise FileNotFoundError
        return self.rev, self.blob

    def put(self, sha, blob):
        assert sha == (self.rev or None)
        self.rev += 1
        self.blob = blob


def test_data(root, live):
    if live:
        db = wk.open_db()
        remote = z.Remote(z.cfg(db, "vault"), z.cfg(db, "rid"), c.FILE)
        key = z.Fernet(z.keyring.get_password(*z.identity(remote)).encode())
        db.close()
    else:
        remote, key = Fake(), z.Fernet(z.Fernet.generate_key())

    def make(label):
        wk.HOME = root / label
        db = wk.open_db()
        c.setup(db)
        return db, wk.HOME

    a, b = make("windows"), make("mac")

    def exchange(pair):
        c.reconcile(*pair, remote, key)

    def invoke(pair, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            c.command(pair[0], args, pair[1])

    def ask(pair, p):
        return str(
            wk.handle(
                pair[0],
                dict(
                    hook_event_name="UserPromptSubmit",
                    session_id="test",
                    cwd=str(pair[1]),
                    prompt=p,
                ),
            )
        )

    prefix = "wk" + uuid.uuid4().hex[:9]
    names = [t + "/" + prefix + t for t in c.TYPES]
    for i, name in enumerate(names):
        src = root / (str(i) + ".md")
        src.write_text("workkit-triggers: 标签" + str(i) + "\nDEMO" + str(i), encoding="utf8")
        invoke(a, "share", name, str(src), "--follow")
    exchange(a)
    exchange(b)
    for i, name in enumerate(names):
        assert "DEMO" + str(i) in ask(b, "使用标签" + str(i))
        assert c.read(c.location(b[1], name)).endswith("DEMO" + str(i))
    assert b"DEMO" not in remote.read()[1]
    assert "DEMO" not in ask(b, "普通提问")
    (root / "0.md").write_text("FOLLOWED", encoding="utf8")
    exchange(a)
    exchange(b)
    assert "FOLLOWED" in ask(b, names[0])
    invoke(a, "detach", names[0])
    c.write(c.location(b[1], names[0]), "REVISED")
    exchange(b)
    exchange(a)
    assert "REVISED" in ask(a, names[0])
    if not live:
        for dev, content in [(a, "left"), (b, "right")]:
            c.write(c.location(dev[1], names[1]), content)
        exchange(a)
        exchange(b)
        assert (
            b[0].execute("select count(*) from library where conflict is not null").fetchone()[0]
            == 1
        )
        assert "right" not in ask(b, names[1])
        invoke(b, "resolve", names[1], "local")
        exchange(b)
        exchange(a)
        assert "right" in ask(a, names[1])
        for action in [lambda: c.checked("skill/../evil"), lambda: c.valid("token=abcdef0123456")]:
            try:
                action()
            except ValueError:
                pass
            else:
                raise AssertionError
    for name in names:
        invoke(a, "unshare", name)
    exchange(a)
    exchange(b)
    for name in names:
        assert not c.location(b[1], name).exists()
    for pair in (a, b):
        pair[0].close()
    print(
        "PASS 3 kinds, encrypted roundtrip, routing, reverse edit, removal",
        "GitHub" if live else "offline + conflict + guards",
    )


def test_release(root):
    key = Ed25519PrivateKey.generate()
    pub = base64.b64encode(key.public_key().public_bytes_raw()).decode()
    for n in u.FILES:
        (root / n).parent.mkdir(parents=True, exist_ok=True)
        (root / n).write_bytes(b"# new\n")
    info = u.manifest(root, "1.1.1")
    signed = {"manifest": info, "signature": base64.b64encode(key.sign(u.canonical(info))).decode()}
    release = {"tag_name": "v1.1.1", "body": json.dumps(signed)}
    assert u.verify(release, pub, "1.1.0") == info
    assert u.verify(release, pub, "1.1.2") is None
    try:
        u.verify(release)
    except InvalidSignature:
        pass
    else:
        raise AssertionError
    hook = root / "workkit.py"
    hook.write_bytes(b"# old\n")
    try:
        u.deploy(root, hook, info, lambda n: b"# tampered\n")
    except ValueError:
        pass
    else:
        raise AssertionError

    def fail(r):
        raise RuntimeError("test failure")

    try:
        u.deploy(root, hook, info, lambda n: b"# new\n", fail)
    except RuntimeError:
        pass
    else:
        raise AssertionError
    assert hook.read_bytes() == b"# old\n"
    saved = next((root / "rollback").iterdir())
    for name in u.FILES:
        assert (saved / name).read_bytes() == (root / name).read_bytes()
    u.deploy(root, hook, info, lambda n: b"# new\n", lambda p: None)
    assert hook.read_bytes() == b"# new\n"
    print("PASS release signature, tampering, downgrade, rollback, install")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        test_release(Path(temp))
        test_data(Path(temp), "--live" in sys.argv)
