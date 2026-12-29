"""Prepare a signed release locally. CI verifies it without access to the signing key."""

import argparse
import base64
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.append(str(Path.home() / ".workkit" / "runtime" / ".deps"))

from workkit_app import VERSION  # noqa: E402
from workkit_app.infrastructure import upgrade  # noqa: E402
from workkit_app.paths import ROOT  # noqa: E402

MARKER = "WORKKIT-SIGNATURE-V1"
NOTES = ROOT / "docs" / "RELEASE.md"
SIGNED = ROOT / "release.json"


def prepare():
    from workkit_app.infrastructure.release_identity import resolve_safe

    signer, _ = resolve_safe()
    if signer is None:
        raise PermissionError("Sign in with the WorkKit maintainer account")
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
