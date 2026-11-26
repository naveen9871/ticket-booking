from collections.abc import Generator

from sqlalchemy import event, inspect, text
from sqlmodel import SQLModel, Session, create_engine

from app.core.config import settings

_sqlite = "sqlite" in settings.DATABASE_URL
engine = create_engine(
    settings.DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False, "timeout": 30} if _sqlite else {},
)


if _sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


def _ensure_column(table: str, column: str, ddl: str) -> None:
    inspector = inspect(engine)
    if table not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns(table)}
    if column in existing:
        return
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    _ensure_column("payment", "provider_payment_id", "provider_payment_id VARCHAR")


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
