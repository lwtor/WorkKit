"""Stable identifiers shared by local stores and session discovery."""

import hashlib


def digest(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()
