"""Exercise the actual update channel with a temporary publisher identity."""

import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from workkit_app.infrastructure import upgrade as u


def test_signed_update_and_recovery(tmp_path, monkeypatch):
    root = tmp_path / "runtime"
    monkeypatch.setattr(u, "ROOT", root)
    for name in u.FILES:
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"# original\n")
    hook = tmp_path / "hook.py"
    hook.write_bytes(b"# original\n")
    meta = root / "updater.json"
    meta.write_text(json.dumps({"hook": str(hook)}))
    info = u.manifest(root, "2.59.1")
    new = b"# new\n"
    info["files"]["workkit.py"] = u.digest(new)
    signer = Ed25519PrivateKey.generate()
    pub = base64.b64encode(signer.public_key().public_bytes_raw()).decode()
    signed = {
        "manifest": info,
        "signature": base64.b64encode(signer.sign(u.canonical(info))).decode(),
    }
    release = {
        "tag_name": "v2.59.1",
        "body": "notes\r\nWORKKIT-SIGNATURE-V1\r\n" + json.dumps(signed),
    }
    verify = u.verify
    with pytest.raises(ValueError, match="Manual feature"):
        verify(release, pub, "2.58.0")
    monkeypatch.setattr(u, "verify", lambda r: verify(r, pub, "2.59.0"))
    calls = []

    def api(endpoint):
        calls.append(endpoint)
        if endpoint.endswith("/latest"):
            return release
        assert endpoint.endswith("/contents/workkit.py?ref=v2.59.1")
        return {"content": base64.b64encode(new).decode()}

    assert u.check_latest(api) == "2.59.1"
    assert hook.read_bytes() == new
    assert u.check_latest(api) == "scheduled"
    assert len(calls) == 2
    u.control("rollback")
    assert hook.read_bytes() == (root / "workkit.py").read_bytes() == b"# original\n"
    assert u.check_latest(api) == "paused"
    u.control("resume")
    assert u.check_latest(api, True) == "2.59.1"
