"""Project paths and database settings (read from .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "output"
LOG_DIR = PROJECT_ROOT / "logs"
SQL_DIR = Path(__file__).resolve().parent / "sql"

load_dotenv(PROJECT_ROOT / ".env")


def load_env_file(path: str | Path) -> None:
    """Use another settings file (e.g. .env.cloud for the hosted database)."""
    path = Path(path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.exists():
        raise FileNotFoundError(f"Settings file not found: {path}")
    load_dotenv(path, override=True)


@dataclass(frozen=True)
class DbSettings:
    host: str
    port: int
    user: str
    password: str
    database: str
    ssl: bool = False

    @property
    def connect_args(self) -> dict:
        """TLS options; hosted databases such as TiDB Cloud require an encrypted connection."""
        if not self.ssl:
            return {}
        import certifi
        return {"ssl_ca": certifi.where(), "ssl_verify_cert": True, "ssl_verify_identity": True}

    @property
    def url(self) -> URL:
        return URL.create(
            "mysql+mysqlconnector",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.database,
            query={"charset": "utf8mb4"},
        )


def db_settings(test: bool = False) -> DbSettings:
    """Connection settings for the main database, or the test database."""
    database = os.getenv("MYSQL_TEST_DATABASE" if test else "MYSQL_DATABASE")
    missing = [k for k in ("MYSQL_USER", "MYSQL_PASSWORD") if not os.getenv(k)]
    if missing or not database:
        raise RuntimeError(
            "Database settings missing. Copy .env.example to .env and fill in "
            f"MYSQL_USER, MYSQL_PASSWORD and MYSQL_DATABASE (missing: {missing or ['database']})."
        )
    return DbSettings(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=database,
        ssl=os.getenv("MYSQL_SSL", "false").strip().lower() in ("1", "true", "yes"),
    )
