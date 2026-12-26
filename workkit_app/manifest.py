"""One explicit file allowlist for installers, release verification and rollback.

Paths are relative to the checkout or runtime root. Keep forward slashes on Windows.
"""

LOCAL_FILES = (
    "workkit_app/infrastructure/persistence/task_repository.py",
    "workkit_app/infrastructure/persistence/__init__.py",
    "workkit_app/infrastructure/migrations.py",
    "workkit_app/application/tasks.py",
    "workkit_app/application/records.py",
    "workkit_app/interfaces/flow_cli.py",
    "kit.py",
    "workkit.py",
    "dashboard.py",
    "setup_hooks.py",
    "workkit_app/__init__.py",
    "workkit_app/paths.py",
    "workkit_app/manifest.py",
    "workkit_app/domain/__init__.py",
    "workkit_app/domain/procedures.py",
    "workkit_app/domain/context.py",
    "workkit_app/application/__init__.py",
    "workkit_app/application/sessions.py",
    "workkit_app/application/flows.py",
    "workkit_app/application/skill_files.py",
    "workkit_app/application/workspace_data.py",
    "workkit_app/infrastructure/__init__.py",
    "workkit_app/infrastructure/database.py",
    "workkit_app/infrastructure/files.py",
    "workkit_app/infrastructure/meter.py",
    "workkit_app/infrastructure/hooks.py",
    "workkit_app/infrastructure/snapshots.py",
    "workkit_app/interfaces/__init__.py",
    "workkit_app/interfaces/cli.py",
    "workkit_app/interfaces/hook.py",
    "workkit_app/interfaces/dashboard.py",
    "workkit_app/data/starter_flows.json",
    "workkit_app/web/index.html",
    "workkit_app/web/styles.css",
    "workkit_app/web/dashboard.js",
)
RUNTIME_FILES = LOCAL_FILES + (
    "sync.py",
    "requirements.txt",
    "workkit_app/application/sync.py",
    "workkit_app/application/capabilities.py",
    "workkit_app/infrastructure/upgrade.py",
)
