"""Database engine and session management."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from collector import models  # noqa: F401 — register tables on SQLModel.metadata


def _apply_sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover — runtime hook
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def get_db_path(data_dir: Path | str = "data") -> Path:
    """Return the SQLite DB file path, ensuring parent dir exists."""
    path = Path(data_dir) / "jobs.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def make_engine(db_path: Path | str | None = None, echo: bool = False):
    """Create a SQLAlchemy engine. Defaults to data/jobs.db with WAL mode."""
    if db_path is None:
        db_path = get_db_path()
    url = f"sqlite:///{db_path}" if not str(db_path).startswith("sqlite") else str(db_path)
    engine = create_engine(url, echo=echo, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", _apply_sqlite_pragmas)
    return engine


def init_db(engine) -> None:
    """Create tables directly (used for tests; production uses alembic)."""
    SQLModel.metadata.create_all(engine)


@contextmanager
def session_scope(engine) -> Iterator[Session]:
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
