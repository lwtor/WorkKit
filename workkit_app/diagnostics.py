"""Shared failure categories and metadata-only diagnostic output."""

import logging
import sqlite3
from typing import Literal


class ValidationError(ValueError):
    """A validation message suitable for the local UI."""


class RevisionConflict(ValidationError):
    """The client needs to reload before writing."""


def report(component: Literal["hook", "dashboard", "sync", "worker"], error: Exception) -> None:
    # Never serialize arguments, URLs, paths, tracebacks or user-controlled text.
    category = "unexpected"
    for kind, code in (
        (RevisionConflict, "conflict"),
        (ValueError, "invalid-input"),
        (sqlite3.Error, "storage"),
        (OSError, "io"),
        (RuntimeError, "runtime"),
    ):
        if isinstance(error, kind):
            category = code
            break
    logging.getLogger("workkit").error("WorkKit %s: %s", component, category)
