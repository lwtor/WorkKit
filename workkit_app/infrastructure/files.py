"""Portable filesystem checks."""

import stat


def linked(path):
    try:
        mode = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(mode.st_mode) or bool(
        getattr(mode, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def linked_path(root, relative):
    """Check each component of a manifest entry, including Windows junctions."""
    from pathlib import Path

    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or linked(root):
        return True
    for part in path.parts:
        root = root / part
        if linked(root):
            return True
    return False
