from collections.abc import Generator  # Type hint for FastAPI dependency generator
from sqlalchemy import create_engine, inspect, text  # SQLAlchemy engine, schema inspection, raw SQL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker  # ORM base & session management

from app.config import settings  # Import normalized DB connection settings


class Base(DeclarativeBase):
    """Declarative base class inherited by all SQLAlchemy ORM models."""
    pass


def _build_engine():
    """Create the SQLAlchemy engine configured for either SQLite or PostgreSQL."""
    db_url = settings.normalized_database_url  # Fetch normalized connection URI
    # SQLite requires check_same_thread=False when accessed across FastAPI worker threads
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    return create_engine(
        db_url,
        connect_args=connect_args,
        pool_pre_ping=True,  # Test idle DB connections before reuse to prevent stale-socket errors
    )


engine = _build_engine()  # Global SQLAlchemy database engine
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)  # Per-request session factory


def init_db() -> None:
    """Create tables if they do not exist and apply lightweight additive migrations."""
    from app.db import models  # noqa: F401  # Register all ORM table classes on Base.metadata

    Base.metadata.create_all(bind=engine)  # Create missing tables on startup

    # Safely add `is_resolved` column to pre-existing SQLite/Postgres databases created before v2
    try:
        insp = inspect(engine)  # Inspect existing schema tables
        if "findings" in insp.get_table_names():  # Check if findings table exists
            cols = {c["name"] for c in insp.get_columns("findings")}  # Collect existing column names
            if "is_resolved" not in cols:  # Migrate only if column is absent
                with engine.begin() as conn:  # Open transactional DDL connection
                    conn.execute(
                        text("ALTER TABLE findings ADD COLUMN is_resolved BOOLEAN NOT NULL DEFAULT 0")
                        if settings.normalized_database_url.startswith("sqlite")
                        else text(
                            "ALTER TABLE findings ADD COLUMN IF NOT EXISTS is_resolved boolean not null default false"
                        )
                    )
    except Exception:
        pass  # Do not block startup if migration is handled externally


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session per FastAPI request and always close it."""
    db = SessionLocal()  # Open new DB session
    try:
        yield db  # Inject session into route handler
    finally:
        db.close()  # Return connection to pool / close SQLite handle
