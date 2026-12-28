"""Database engine and sessions. SQLite locally, PostgreSQL in production."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings


def _normalise_url(url: str) -> str:
    # Hosts often give "postgres://"; SQLAlchemy needs a dialect name and we use psycopg 3.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def make_engine(url: str) -> Engine:
    url = _normalise_url(url)
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            # One shared connection, so an in-memory database survives between requests (tests).
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    # prepare_threshold=None: no server-side prepared statements, which connection poolers
    # such as Neon's (PgBouncer in transaction mode) can't keep track of.
    return create_engine(url, pool_pre_ping=True, connect_args={"prepare_threshold": None})


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables() -> None:
    from app import models  # noqa: F401  (registers the tables)

    Base.metadata.create_all(engine)
