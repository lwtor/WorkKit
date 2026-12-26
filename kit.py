"""Offline WorkKit commands. No imports from skill directories."""
import argparse
import json
import re
from pathlib import Path


def inspect_skill(path):
    issues = []
    fields = {}
    if path.is_symlink() or path.parent.is_symlink():
        issues.append("link")
    else:
        try:
            with path.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                issues.append("too-large")
            else:
                lines = raw.decode("utf-8-sig").splitlines()
                if not lines or lines[0] != "---" or "---" not in lines[1:]:
                    issues.append("frontmatter")
                else:
                    end = lines.index("---", 1)
                    for line in lines[1:end]:
                        key, sep, value = line.partition(":")
                        if sep and key in ("name", "description"):
                            if key in fields:
                                issues.append("duplicate-" + key)
                            fields[key] = value.strip().strip("'\"").strip()
                    if not any(line.strip() for line in lines[end+1:]):
                        issues.append("empty-body")
        except (OSError, UnicodeError):
            issues.append("unreadable")
    name = fields.get("name", "")
    desc = fields.get("description", "")
    if len(name) > 64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name):
        issues.append("name")
    elif name != path.parent.name:
        issues.append("directory-mismatch")
    if not desc or len(desc) > 1024 or desc.startswith(("#", "|", ">")):
        issues.append("description")
    return dict(path=str(path), name=name, description=desc, issues=issues)


def audit(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Expected a local skill directory")
    if (root / "SKILL.md").exists():
        paths = [root / "SKILL.md"]
    else:
        paths = [p / "SKILL.md" for p in sorted(root.iterdir())
                 if not p.name.startswith(".") and (p.is_symlink() or p.is_dir())]
    if not paths:
        raise ValueError("No skills found")
    return [inspect_skill(p) for p in paths]


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    lint = commands.add_parser("audit")
    lint.add_argument("source", type=Path)
    args = parser.parse_args()
    try:
        rows = audit(args.source)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return int(any(row["issues"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
