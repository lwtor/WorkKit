"""Canonical, portable package identity used by imports and recovery checks."""

import hashlib
import json


def file_digest(body: bytes, executable: bool) -> str:
    return ("x:" if executable else "f:") + hashlib.sha256(body).hexdigest()


def revision(manifest: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
