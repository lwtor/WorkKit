import base64
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from workkit_app.infrastructure import installer
from workkit_app.infrastructure import release_identity as identity


@pytest.fixture
def channel(monkeypatch):
    key = Ed25519PrivateKey.generate()
    raw = base64.urlsafe_b64encode(key.private_bytes_raw())
    monkeypatch.setattr(identity, "PUBLIC", base64.b64encode(key.public_key().public_bytes_raw()))
    pw = Fernet.generate_key()
    state = SimpleNamespace(
        account={"id": identity.OWNER_ID, "login": identity.OWNER},
        private=True,
        raw=None,
        reads=[],
        writes=0,
        cipher=Fernet(pw).encrypt(raw),
    )

    def api(path):
        state.reads.append(path)
        if path == "user":
            return state.account
        if path == "repos/" + identity.VAULT:
            return dict(
                id=22,
                owner=state.account,
                full_name=identity.VAULT,
                private=state.private,
                visibility="private" if state.private else "public",
            )
        if path == "repositories/22/commits/HEAD":
            return {"sha": "a" * 40}
        assert path.endswith("?ref=" + "a" * 40)
        blob = state.cipher if "release-signing.fernet" in path else pw
        return dict(
            type="file",
            encoding="base64",
            size=len(blob),
            content=base64.b64encode(blob).decode("ascii"),
        )

    def save(*args):
        state.writes += 1
        state.raw = args[-1]

    monkeypatch.setattr(identity, "gh", api)
    monkeypatch.setattr(identity.keyring, "get_password", lambda *_: state.raw)
    monkeypatch.setattr(identity.keyring, "set_password", save)
    backend = type("Backend", (), {"__module__": "keyring.backends.macOS"})
    monkeypatch.setattr(identity.keyring, "get_keyring", backend)
    return state


def test_restore_once(channel):
    first, status = identity.resolve_safe()
    assert status == "restored"
    channel.reads.clear()
    second, status = identity.resolve_safe()
    assert status == "ready" and channel.writes == 1 and channel.reads == ["user"]
    first.public_key().verify(second.sign(b"sample"), b"sample")


def test_non_owner(channel):
    channel.account["id"] = 123
    assert identity.resolve_safe() == (None, "not-maintainer")
    assert channel.reads == ["user"] and channel.writes == 0


@pytest.mark.parametrize("failure", ["public", "corrupt", "mismatch", "existing", "locked"])
def test_bad_identity(channel, monkeypatch, failure):
    if failure == "public":
        channel.private = False
    if failure == "corrupt":
        channel.cipher = b"bad"
    if failure == "mismatch":
        monkeypatch.setattr(identity, "PUBLIC", base64.b64encode(bytes(32)))
    if failure == "existing":
        channel.raw = "old"
    if failure == "locked":
        monkeypatch.setattr(identity.keyring, "get_keyring", lambda: None)
    with pytest.raises(RuntimeError, match="unavailable"):
        identity.resolve_safe()
    assert not channel.writes


def test_install_invokes_recovery_after_activation(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(installer, "ROOT", tmp_path)
    monkeypatch.setattr(
        installer, "full_plan", lambda *_: dict(blockers=[], dependencies="install")
    )
    monkeypatch.setattr(installer, "inspect_hooks", lambda: (None, None))
    for name in ("stage_full", "activate_full", "restore_release", "schedule"):
        monkeypatch.setattr(installer, name, lambda *args, n=name: calls.append(n))
    monkeypatch.setattr(installer.desktop, "configure", lambda *_: calls.append("desktop"))
    for action in ("join", "refresh", "create"):
        calls.clear()
        installer.install_full(SimpleNamespace(action=action, prepare_only=False))
        assert calls == ["stage_full", "activate_full", "restore_release", "schedule", "desktop"]
