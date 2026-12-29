# Quant Trading Intelligence - Database Connection

import sqlite3
from pathlib import Path
from typing import Optional, ContextManager

from app.config import DATABASE_PATH


class DatabaseConnection:
    """Manages SQLite database connections with transaction support."""

    def __init__(self, db_path: str = str(DATABASE_PATH)):
        self.db_path = db_path
        self._connection: Optional[sqlite3.Connection] = None

    def connect(self) -> sqlite3.Connection:
        """Establish a new database connection."""
        self._connection = sqlite3.connect(self.db_path)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._connection.execute("PRAGMA busy_timeout=30000")
        return self._connection

    def get_connection(self) -> sqlite3.Connection:
        """Get an existing connection, establishing one if needed."""
        if self._connection is None:
            return self.connect()
        return self._connection

    def execute(self, sql: str, parameters: tuple = ()) -> sqlite3.Cursor:
        """Execute a SQL statement."""
        conn = self.get_connection()
        return conn.execute(sql, parameters)

    def executemany(self, sql: str, parameters: list) -> sqlite3.Cursor:
        """Execute a SQL statement multiple times."""
        conn = self.get_connection()
        return conn.executemany(sql, parameters)

    def fetchone(self, sql: str, parameters: tuple = ()) -> Optional[tuple]:
        """Fetch a single row."""
        conn = self.get_connection()
        return conn.fetchone(sql, parameters)

    def fetchall(self, sql: str, parameters: tuple = ()) -> list:
        """Fetch all rows."""
        conn = self.get_connection()
        return conn.fetchall(sql, parameters)

    def commit(self) -> None:
        """Commit the current transaction."""
        conn = self.get_connection()
        conn.commit()

    def rollback(self) -> None:
        """Rollback the current transaction."""
        conn = self.get_connection()
        conn.rollback()

    def close(self) -> None:
        """Close the database connection."""
        if self._connection:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> 'DatabaseConnection':
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        if exc_type:
            self.rollback()
        else:
            self.commit()
        self.close()