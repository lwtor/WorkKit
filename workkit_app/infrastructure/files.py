"""Portable filesystem checks."""

import stat
from pathlib import Path


def linked(path: Path) -> bool:
    try:
        mode = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(mode.st_mode) or bool(
        getattr(mode, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def linked_path(root: Path, relative: str) -> bool:
    """Check each component of a manifest entry, including Windows junctions."""

    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or linked(root):
        return True
    for part in path.parts:
        root = root / part
        if linked(root):
            return True
    return False
