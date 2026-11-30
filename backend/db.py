"""Database access helper supporting PostgreSQL+PostGIS and local SQLite."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from config.settings import DEFAULT_SQLITE_PATH


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    if not DEFAULT_SQLITE_PATH.exists():
        raise RuntimeError(
            f"Database not initialized at {DEFAULT_SQLITE_PATH}. Run `python run_pipeline.py` first."
        )
    conn = sqlite3.connect(DEFAULT_SQLITE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def query_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def query_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None


def execute_write(sql: str, params: tuple[Any, ...] = ()) -> int:
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return int(cur.lastrowid)
