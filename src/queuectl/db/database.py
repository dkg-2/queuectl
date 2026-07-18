"""SQLite database initialization and connection management."""

import os
import sqlite3
from pathlib import Path


# Default database directory: ~/.queuectl/
DEFAULT_DB_DIR = Path.home() / ".queuectl"
DEFAULT_DB_PATH = DEFAULT_DB_DIR / "queuectl.db"

# Allow override via environment variable (useful for testing)
_db_path_override: str | None = None


def set_db_path(path: str | Path) -> None:
    """Override the database path (primarily for testing)."""
    global _db_path_override
    _db_path_override = str(path)


def get_db_path() -> str:
    """Get the current database file path."""
    if _db_path_override:
        return _db_path_override

    env_path = os.environ.get("QUEUECTL_DB_PATH")
    if env_path:
        return env_path

    return str(DEFAULT_DB_PATH)


def get_connection() -> sqlite3.Connection:
    """Create and return a new database connection.

    The caller is responsible for closing the connection.
    Uses WAL mode for better concurrent read/write performance.
    """
    db_path = get_db_path()

    # Ensure the directory exists
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row  # Access columns by name
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")  # Wait up to 5s on locks
    conn.execute("PRAGMA foreign_keys=ON")

    return conn


def init_db() -> None:
    """Initialize the database schema. Safe to call multiple times."""
    conn = get_connection()
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    command TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending'
        CHECK(state IN ('pending', 'processing', 'completed', 'failed', 'dead')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    error_message TEXT,
    locked_by TEXT,
    locked_at TEXT,
    next_retry_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state);
CREATE INDEX IF NOT EXISTS idx_jobs_next_retry ON jobs(state, next_retry_at);

CREATE TABLE IF NOT EXISTS config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workers (
    id TEXT PRIMARY KEY,
    pid INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running'
        CHECK(status IN ('running', 'stopping', 'stopped'))
);
"""
