"""Prepare a signed release locally. CI verifies it without access to the signing key."""

import argparse
import base64
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from workkit_app import VERSION
from workkit_app.infrastructure import upgrade
from workkit_app.paths import ROOT

MARKER = "WORKKIT-SIGNATURE-V1"
NOTES = ROOT / "docs" / "RELEASE.md"
SIGNED = ROOT / "release.json"


def prepare():
    import keyring

    raw = keyring.get_password("WorkKit.Release", "lwtor/WorkKit-v1")
    if not raw:
        raise RuntimeError("Missing local release identity")
    signer = Ed25519PrivateKey.from_private_bytes(base64.urlsafe_b64decode(raw))
    if signer.public_key().public_bytes_raw() != base64.b64decode(upgrade.PUBLIC):
        raise ValueError("Unexpected release identity")
    info = upgrade.manifest(ROOT, VERSION)
    info["notes_sha256"] = upgrade.digest(NOTES.read_bytes())
    signature = base64.b64encode(signer.sign(upgrade.canonical(info))).decode()
    SIGNED.write_bytes(upgrade.canonical(dict(manifest=info, signature=signature)) + b"\n")


def render():
    notes = NOTES.read_text(encoding="utf8").strip()
    if MARKER in notes or not notes.startswith("# WorkKit " + VERSION + "\n"):
        raise ValueError("Release notes must match the current version")
    body = notes + "\n\n" + MARKER + "\n" + SIGNED.read_text(encoding="utf8").strip()
    major, minor, _ = VERSION.split(".")
    verified = upgrade.verify(
        dict(body=body, tag_name="v" + VERSION), current=f"{major}.{minor}.0-rc"
    )
    expected = upgrade.manifest(ROOT, VERSION)
    expected["notes_sha256"] = upgrade.digest(NOTES.read_bytes())
    if verified != expected or len(body) > 120000:
        raise ValueError("Release does not match checkout")
    return body


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("prepare", "verify"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    body = render()
    if args.output:
        args.output.write_bytes(body.encode())
    print("v" + VERSION)
