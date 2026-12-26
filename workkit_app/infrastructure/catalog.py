"""Local skill catalog. Store original bytes without extracting scripts on import."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Iterator

from workkit_app.infrastructure.files import linked
from workkit_app.paths import workspace_home


@contextmanager
def catalog() -> Iterator[sqlite3.Connection]:
    home = workspace_home()
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = home / "packages.sqlite"
    if linked(home) or linked(path):
        raise ValueError("Linked catalog")
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
        create table if not exists versions(name text,revision text,origin text,created text default current_timestamp,primary key(name,revision));
        create table if not exists contents(name text,revision text,path text,body blob,executable integer,primary key(name,revision,path));
        create table if not exists deployments(target text primary key,name text,current text,previous text);
        """)
        with db:
            db.execute("begin immediate")
            yield db


def versions(db: sqlite3.Connection, name: str | None = None) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in db.execute(
            "select * from versions where ? is null or name=? order by rowid desc", (name, name)
        )
    ]


def save(
    db: sqlite3.Connection,
    name: str,
    revision: str,
    origin: str,
    files: dict[str, bytes],
    executable: tuple[str, ...],
) -> None:
    if db.execute(
        "insert or ignore into versions(name,revision,origin) values(?,?,?)",
        (name, revision, origin),
    ).rowcount:
        db.executemany(
            "insert into contents values(?,?,?,?,?)",
            ((name, revision, key, value, key in executable) for key, value in files.items()),
        )


def recent_packages(home: Path) -> list[dict[str, Any]]:
    """Read metadata only, without opening a writer or exposing local source paths."""
    path = home / "packages.sqlite"
    if linked(home) or linked(path):
        raise ValueError("Linked catalog")
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [
            dict(r)
            for r in db.execute("""
            select v.name,v.revision,v.created,
            (select count(*) from contents c where c.name=v.name and c.revision=v.revision) as files,
            (select count(*) from deployments d where d.name=v.name and d.current=v.revision) as installs
            from versions v order by v.rowid desc limit 100
        """)
        ]


@contextmanager
def read_catalog(home: Path) -> Iterator[sqlite3.Connection]:
    path = home / "packages.sqlite"
    if linked(home) or linked(path) or not path.is_file():
        raise ValueError("Unavailable package catalog")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("begin")
        yield db


def inspect_catalog(db: sqlite3.Connection) -> dict[str, int]:
    """Verify all embedded revisions and deployment references without writing files."""
    from workkit_app.domain.package_manifest import file_digest, revision

    for table, column in (
        ("contents", "revision"),
        ("deployments", "current"),
        ("deployments", "previous"),
    ):
        if db.execute(f"""select 1 from {table} t left join versions v
            on v.name=t.name and v.revision=t.{column}
            where t.{column} is not null and v.name is null limit 1""").fetchone():
            raise ValueError("Unknown package revision in snapshot")
    count = 0
    for name, expected in db.execute("select name,revision from versions"):
        files = {}
        for key, content, flag in db.execute(
            "select path,body,executable from contents where name=? and revision=?",
            (name, expected),
        ):
            if not isinstance(content, bytes) or flag not in (0, 1) or not isinstance(key, str):
                raise ValueError("Malformed package file")
            files[key] = file_digest(content, bool(flag))
        if "SKILL.md" not in files or revision(files) != expected:
            raise ValueError("Damaged package revision")
        count += 1
    return dict(
        package_versions=count,
        package_deployments=db.execute("select count(*) from deployments").fetchone()[0],
    )
