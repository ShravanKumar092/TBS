"""Restore a PostgreSQL backup into an isolated temporary database and inspect it."""
import argparse
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import psycopg
from sqlalchemy.engine import make_url

from .database_backup import _postgres_environment


def verify_postgres_restore(database_url: str, backup_path: str | Path) -> str:
    backup = Path(backup_path).resolve()
    if not backup.is_file():
        raise FileNotFoundError("Backup file was not found")
    for executable in ("pg_restore", "createdb", "dropdb"):
        if shutil.which(executable) is None:
            raise RuntimeError(f"{executable} is required for a PostgreSQL restore check")
    parsed = make_url(database_url)
    environment = _postgres_environment(database_url)
    target = f"encore_restore_check_{uuid.uuid4().hex[:12]}"
    admin_environment = environment.copy()
    admin_environment["PGDATABASE"] = "postgres"
    created = False
    try:
        subprocess.run(["createdb", "--maintenance-db=postgres", "--template=template0", "--encoding=UTF8", target], env=admin_environment, check=True, capture_output=True, text=True)
        created = True
        subprocess.run(["pg_restore", "--exit-on-error", "--no-owner", "--dbname", target, str(backup)], env=environment, check=True, capture_output=True, text=True)
        with psycopg.connect(host=parsed.host, port=parsed.port or 5432, user=parsed.username, password=parsed.password, dbname=target, sslmode=parsed.query.get("sslmode", "prefer")) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT version_num FROM alembic_version")
                versions = cursor.fetchall()
                if len(versions) != 1:
                    raise RuntimeError("Restored database has no single Alembic schema version")
                cursor.execute("SELECT count(*) FROM users")
                user_count = cursor.fetchone()[0]
        return f"schema={versions[0][0]}, users={user_count}"
    finally:
        if created:
            subprocess.run(["dropdb", "--if-exists", "--maintenance-db=postgres", target], env=admin_environment, check=True, capture_output=True, text=True)


def verify_sqlite_restore(backup_path: str | Path) -> str:
    import sqlite3
    backup = Path(backup_path)
    with sqlite3.connect(f"file:{backup.resolve().as_posix()}?mode=ro", uri=True) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError("SQLite backup failed its integrity check")
        version_table = connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='alembic_version'").fetchone()
        if not version_table:
            raise RuntimeError("Restored SQLite database is missing its Alembic version table")
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    return f"schema={version}, integrity={result}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True)
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL", "sqlite:///./tickets.db")
    backend = make_url(database_url).get_backend_name()
    if backend == "postgresql":
        result = verify_postgres_restore(database_url, args.backup)
    elif backend == "sqlite":
        result = verify_sqlite_restore(args.backup)
    else:
        parser.error("Only SQLite and PostgreSQL restore checks are supported")
    print(f"Backup restore check passed: {result}")


if __name__ == "__main__":
    main()
