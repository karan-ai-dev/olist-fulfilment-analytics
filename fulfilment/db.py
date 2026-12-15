"""Database engine and SQL-file helpers."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import SQL_DIR, db_settings


def get_engine(test: bool = False) -> Engine:
    settings = db_settings(test)
    return create_engine(settings.url, connect_args=settings.connect_args,
                         pool_pre_ping=True, pool_recycle=280)


def is_tidb(engine: Engine) -> bool:
    """TiDB is MySQL-compatible but has no stored procedures."""
    with engine.connect() as conn:
        return "tidb" in conn.exec_driver_sql("SELECT VERSION()").scalar().lower()


def split_statements(sql: str) -> list[str]:
    """Split a SQL script on semicolons that end a line.

    Files that hold one compound statement (procedures) start with the marker
    `-- single-statement` and are returned whole.
    """
    if sql.lstrip().startswith("-- single-statement"):
        return [sql.strip()]
    no_comments = re.sub(r"^\s*--.*$", "", sql, flags=re.MULTILINE)
    return [s.strip() for s in re.split(r";\s*$", no_comments, flags=re.MULTILINE) if s.strip()]


def run_sql_file(engine: Engine, path: Path) -> int:
    statements = split_statements(Path(path).read_text(encoding="utf-8"))
    with engine.begin() as conn:
        for stmt in statements:
            conn.exec_driver_sql(stmt)
    return len(statements)


def create_schema(engine: Engine) -> None:
    """(Re)create all tables, then views and stored procedures (procedures skipped on TiDB)."""
    run_sql_file(engine, SQL_DIR / "schema.sql")
    folders = ("views",) if is_tidb(engine) else ("views", "procedures")
    for folder in folders:
        for path in sorted((SQL_DIR / folder).glob("*.sql")):
            run_sql_file(engine, path)


def read_sql(engine: Engine, sql: str, params: dict | None = None) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})
