"""SQLite access layer: schema creation, upserts and query helpers (Python DB-API)."""
from __future__ import annotations

import math
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, Sequence

import pandas as pd

from . import config

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _sqrt(x):
    return math.sqrt(x) if x is not None and x >= 0 else None


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path or config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    # Guarantee SQRT() exists even on SQLite builds without math functions.
    conn.create_function("SQRT", 1, _sqrt, deterministic=True)
    return conn


@contextmanager
def session(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text())


def upsert(conn: sqlite3.Connection, table: str, columns: Sequence[str], rows: Iterable[Sequence]) -> int:
    """INSERT OR REPLACE rows via cursor.executemany; returns number of rows written."""
    rows = list(rows)
    if not rows:
        return 0
    placeholders = ", ".join("?" for _ in columns)
    sql = f"INSERT OR REPLACE INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    cur = conn.cursor()
    cur.executemany(sql, rows)
    return len(rows)


def upsert_df(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> int:
    clean = df.astype(object).where(pd.notna(df), None)
    return upsert(conn, table, list(clean.columns), clean.itertuples(index=False, name=None))


def log_run(conn: sqlite3.Connection, source: str, rows: int, status: str, message: str = "") -> None:
    conn.execute(
        "INSERT INTO etl_runs (source, rows, status, message) VALUES (?, ?, ?, ?)",
        (source, rows, status, message[:500]),
    )


def read_sql(conn: sqlite3.Connection, sql: str, params: Sequence | dict | None = None) -> pd.DataFrame:
    return pd.read_sql_query(sql, conn, params=params)


def table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = ["cryptocurrencies", "crypto_prices", "oil_prices", "stock_prices"]
    out = {}
    for t in tables:
        try:
            out[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.OperationalError:
            out[t] = 0
    return out
