"""PostgreSQL access and schema migrations (ADR-0012, ADR-0014).

``DATABASE_URL`` names the database (the Dev Container sets it). Migrations are plain SQL files in
``iaiep/migrations`` named ``NNNN_name.sql``, applied in order, each in its own transaction, and never changed once
applied: a change is a new migration. ``schema`` selects a PostgreSQL schema, so tests can work in a throw-away
schema of the development database.

    uv run iaiep-db migrate
"""

import argparse
import logging
import os
import re
import sys
from importlib import resources

import psycopg
from psycopg.rows import dict_row

from iaiep.config import ConfigError

log = logging.getLogger(__name__)
MIGRATION = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")

type Connection = psycopg.Connection[dict[str, object]]


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise ConfigError("DATABASE_URL is not set")
    return url


def connect(url: str | None = None, schema: str | None = None) -> Connection:
    options = f"-c search_path={schema}" if schema else ""
    return psycopg.connect(url or database_url(), row_factory=dict_row, options=options)


def migrations() -> list[tuple[int, str, str]]:
    """(version, file name, SQL) of every migration, in order."""
    found = []
    for item in resources.files("iaiep.migrations").iterdir():
        if m := MIGRATION.match(item.name):
            found.append((int(m[1]), item.name, item.read_text(encoding="utf-8")))
    found.sort()
    versions = [v for v, _, _ in found]
    if versions != list(range(1, len(versions) + 1)):
        raise RuntimeError(f"migration versions must be 1..n without gaps: {versions}")
    return found


def migrate(conn: Connection) -> list[str]:
    """Apply the migrations not applied yet; returns their file names."""
    with conn.transaction():
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migration "
            "(version integer PRIMARY KEY, name text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())"
        )
    applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migration")}
    done = []
    for version, name, sql in migrations():
        if version in applied:
            continue
        with conn.transaction():
            conn.execute(sql.encode())  # migration files are trusted, static SQL
            conn.execute("INSERT INTO schema_migration (version, name) VALUES (%s, %s)", (version, name))
        log.info("applied migration %s", name)
        done.append(name)
    return done


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-db", description="Database administration.")
    parser.add_argument("command", choices=["migrate"])
    parser.add_argument("--schema", help="PostgreSQL schema (default: the user's search path)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        with connect(schema=args.schema) as conn:
            done = migrate(conn)
    except (ConfigError, psycopg.Error, RuntimeError) as exc:
        print(f"Database error: {exc}", file=sys.stderr)
        return 2
    print(f"{len(done)} migrations applied" if done else "database is up to date")
    return 0
