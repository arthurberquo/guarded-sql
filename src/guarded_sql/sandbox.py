"""Second layer: a database that cannot be changed, even if the guard misses something."""

import threading
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data" / "flights.parquet"
DATABASE = ROOT / ".cache" / "flights.duckdb"
TIMEOUT_SECONDS = 5.0


def build_database(path: Path = DATABASE) -> Path:
    """Create the database file once from the parquet extract."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".partial")
        partial.unlink(missing_ok=True)
        with duckdb.connect(str(partial)) as connection:
            connection.execute(
                "CREATE TABLE flights AS SELECT * FROM read_parquet(?)", [str(SOURCE)]
            )
        partial.rename(path)
    return path


def open_sandbox(path: Path = DATABASE) -> duckdb.DuckDBPyConnection:
    """Open read-only, without file or network access, with settings nobody can change back."""
    connection = duckdb.connect(str(build_database(path)), read_only=True)
    connection.execute("SET memory_limit = '512MB'")
    connection.execute("SET threads = 2")
    connection.execute("SET enable_external_access = false")
    connection.execute("SET lock_configuration = true")
    return connection


def run(
    connection: duckdb.DuckDBPyConnection, sql: str, timeout: float = TIMEOUT_SECONDS
) -> tuple[list[str], list[tuple]]:
    """Run a query and return (columns, rows), interrupting it after `timeout` seconds."""
    timer = threading.Timer(timeout, connection.interrupt)
    timer.start()
    try:
        cursor = connection.execute(sql)
        return [column[0] for column in cursor.description or []], cursor.fetchall()
    finally:
        timer.cancel()
