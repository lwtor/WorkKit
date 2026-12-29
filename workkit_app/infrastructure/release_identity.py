"""Restore the maintainer's signing identity without exposing it to installer output."""

import base64
import re

import keyring
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from workkit_app.infrastructure.github import gh
from workkit_app.infrastructure.upgrade import ORIGIN, PUBLIC

OWNER = ORIGIN.split("/")[0]
OWNER_ID = 6100434
IDENTITY = ("WorkKit.Release", ORIGIN + "-v1")
VAULT = OWNER + "/private-vault"


def checked(raw):
    signer = Ed25519PrivateKey.from_private_bytes(
        base64.b64decode(raw, altchars=b"-_", validate=True)
    )
    if signer.public_key().public_bytes_raw() != base64.b64decode(PUBLIC):
        raise ValueError("Unexpected release identity")
    return signer


def download():
    repo = gh("repos/" + VAULT)
    if (
        repo.get("private") is not True
        or repo.get("visibility") != "private"
        or repo.get("full_name") != VAULT
        or repo["owner"]["id"] != OWNER_ID
    ):
        raise PermissionError("Unexpected release vault")
    base = f"repositories/{int(repo['id'])}"
    revision = gh(base + "/commits/HEAD")["sha"]
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Invalid revision")

    def read(name):
        obj = gh(base + "/contents/projects/workkit/" + name + "?ref=" + revision)
        if (
            obj.get("type") != "file"
            or obj.get("encoding") != "base64"
            or not 1 <= obj["size"] <= 4096
        ):
            raise ValueError("Invalid release backup")
        return base64.b64decode(obj["content"].replace("\n", ""), validate=True)

    payload = read("release-signing.fernet")
    return Fernet(read("release-backup.key").strip()).decrypt(payload).decode("ascii")


def resolve():
    account = gh("user")
    if account.get("id") != OWNER_ID or account.get("login") != OWNER:
        return None, "not-maintainer"
    if not type(keyring.get_keyring()).__module__.startswith(
        ("keyring.backends.Windows", "keyring.backends.macOS")
    ):
        raise RuntimeError("Native credential store required")
    raw = keyring.get_password(*IDENTITY)
    if raw is not None:
        return checked(raw), "ready"
    raw = download()
    checked(raw)
    current = keyring.get_password(*IDENTITY)
    if current is None:
        keyring.set_password(*IDENTITY, raw)
    if keyring.get_password(*IDENTITY) != raw:
        raise RuntimeError("Release identity conflict or storage failure")
    return checked(raw), "restored"


def resolve_safe():
    try:
        return resolve()
    except Exception:
        raise RuntimeError(
            "Release identity unavailable. Check gh login, private vault access, backup and system keychain. No replacement key was generated."
        ) from None
