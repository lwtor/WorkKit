"""Keep the dependency direction and runtime inventories explicit."""

import ast
from pathlib import Path
from tempfile import TemporaryDirectory

from workkit_app.infrastructure.files import linked_path
from workkit_app.manifest import LOCAL_FILES, RUNTIME_FILES
from workkit_app.paths import ROOT

package = ROOT / "workkit_app"
allowed = {
    "domain": {"domain"},
    "infrastructure": {"infrastructure", "domain", "paths", "manifest"},
    "application": {"diagnostics", "application", "domain", "infrastructure", "paths", "manifest"},
    "interfaces": {
        "diagnostics",
        "interfaces",
        "application",
        "domain",
        "infrastructure",
        "paths",
        "manifest",
    },
}
for path in package.rglob("*.py"):
    layer = path.relative_to(package).parts[0]
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.ImportFrom):
            assert not node.level, (path, "use absolute imports")
            names = [node.module + "." + alias.name for alias in node.names]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        else:
            continue
        for name in names:
            if name.startswith("workkit_app."):
                dependency = name.split(".")[1]
                assert dependency in allowed.get(layer, set()) | {"VERSION"}, (path, name)

files = {
    p.relative_to(ROOT).as_posix()
    for p in package.rglob("*")
    if p.suffix in {".py", ".js", ".css", ".html", ".json"}
}
files -= {"workkit_app/infrastructure/installer.py", "workkit_app/interfaces/mcp.py"}
runtime = {f for f in RUNTIME_FILES if f.startswith("workkit_app/")}
assert runtime == files, runtime ^ files
for group in (LOCAL_FILES, RUNTIME_FILES):
    assert len(group) == len(set(group))
    for entry in group:
        assert not linked_path(ROOT, entry) and (ROOT / entry).is_file(), entry
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    assert linked_path(root, "../outside")
    try:
        (root / "nested").symlink_to(root, target_is_directory=True)
    except OSError:
        pass  # Windows may require developer mode
    else:
        assert linked_path(root, "nested/module.py")
print("PASS dependency boundaries and runtime inventories")
