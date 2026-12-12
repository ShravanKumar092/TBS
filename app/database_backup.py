"""Create an explicit, checksummed database backup without logging credentials."""
import argparse
import hashlib
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

from sqlalchemy.engine import make_url


def _postgres_environment(database_url: str) -> dict[str, str]:
    parsed = make_url(database_url)
    environment = os.environ.copy()
    environment.update({
        "PGHOST": parsed.host or "localhost",
        "PGPORT": str(parsed.port or 5432),
        "PGUSER": parsed.username or "",
        "PGDATABASE": parsed.database or "",
    })
    if parsed.password is not None:
        environment["PGPASSWORD"] = parsed.password
    if parsed.query.get("sslmode"):
        environment["PGSSLMODE"] = parsed.query["sslmode"]
    return environment


def backup_database(database_url: str, output: str | Path) -> str:
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    backend = make_url(database_url).get_backend_name()
    if backend == "sqlite":
        source_path = make_url(database_url).database
        if not source_path or source_path == ":memory:":
            raise ValueError("A file-backed SQLite database is required for backups")
        source_path = Path(source_path)
        if not source_path.is_absolute():
            source_path = Path.cwd() / source_path
        if not source_path.is_file():
            raise FileNotFoundError("SQLite database file was not found")
        with sqlite3.connect(source_path) as source, sqlite3.connect(destination) as backup:
            source.backup(backup)
            result = backup.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise RuntimeError("SQLite backup failed its integrity check")
    elif backend == "postgresql":
        if shutil.which("pg_dump") is None:
            raise RuntimeError("pg_dump is required to back up PostgreSQL")
        command = ["pg_dump", "--format=custom", "--no-owner", "--file", str(destination)]
        subprocess.run(command, env=_postgres_environment(database_url), check=True, capture_output=True, text=True)
    else:
        raise ValueError("Only SQLite and PostgreSQL backups are supported")
    try:
        os.chmod(destination, 0o600)
    except OSError:
        pass
    digest = hashlib.sha256()
    with destination.open("rb") as backup_file:
        for block in iter(lambda: backup_file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def prune_backups(directory: str | Path, keep: int = 7) -> None:
    if keep < 1:
        raise ValueError("At least one backup must be retained")
    root = Path(directory).resolve()
    candidates = sorted((p for p in root.glob("encore-*") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in candidates[keep:]:
        if stale.resolve().parent == root:
            stale.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--keep", type=int, default=7)
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL", "sqlite:///./tickets.db")
    checksum = backup_database(database_url, args.output)
    prune_backups(Path(args.output).parent, args.keep)
    print(f"Backup created: {Path(args.output).name}; sha256={checksum}")


if __name__ == "__main__":
    main()
