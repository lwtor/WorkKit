"""Portable filesystem checks."""

import re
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


def linked_path(root: Path, relative: str | Path) -> bool:
    """Check each component of a manifest entry, including Windows junctions."""

    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or linked(root):
        return True
    for part in path.parts:
        root = root / part
        if linked(root):
            return True
    return False


def check_part(part: str) -> None:
    if (
        not part
        or part.startswith(".")
        or part.endswith((" ", "."))
        or re.search(r'[<>:"/\\|?*\x00-\x1f]', part)
        or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", part.split(".")[0], re.I)
    ):
        raise ValueError(f"Unsupported hidden or nonportable path: {part!r}")
