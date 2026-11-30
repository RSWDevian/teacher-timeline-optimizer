import logging
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

log = logging.getLogger(__name__)


def _normalize_db_url(url: str) -> str:
    """Make provider URLs (Neon, Vercel Postgres, Heroku…) usable by SQLAlchemy + psycopg 3."""
    url = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def _postgres_engine_kwargs() -> dict:
    return {
        "pool_pre_ping": True,   # serverless connections go stale between invocations
        "pool_size": 1,
        "max_overflow": 2,
        "pool_recycle": 300,
        # Neon/Vercel Postgres URLs usually go through PgBouncer in transaction mode,
        # where psycopg's automatic server-side prepared statements can collide.
        "connect_args": {"prepare_threshold": None},
    }


def _default_sqlite_path() -> str:
    explicit = os.environ.get("TIMETABLE_DB")
    if explicit:
        return explicit
    if os.environ.get("VERCEL"):
        # The deployment filesystem is read-only except /tmp. Data here is temporary
        # and per-instance, so set DATABASE_URL for real use.
        log.warning("DATABASE_URL is not set on Vercel; using temporary SQLite in /tmp.")
        return "/tmp/timetable.db"
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "timetable.db")


DATABASE_URL = os.environ.get("DATABASE_URL")

if DATABASE_URL:
    engine = create_engine(_normalize_db_url(DATABASE_URL), **_postgres_engine_kwargs())
else:
    DB_PATH = _default_sqlite_path()
    engine = create_engine(
        f"sqlite:///{DB_PATH}",
        connect_args={"check_same_thread": False},
    )

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


_initialized = False


def init_db():
    global _initialized
    import db_models  # noqa: F401  (registers model metadata)
    Base.metadata.create_all(bind=engine)
    _initialized = True


def get_db():
    # Serverless hosts (Vercel) may not run FastAPI startup hooks, so make sure the
    # tables exist on first use. create_all is idempotent; this runs once per process.
    if not _initialized:
        init_db()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
