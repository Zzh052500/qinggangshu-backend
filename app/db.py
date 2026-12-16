from sqlalchemy import event
from sqlmodel import create_engine, Session, SQLModel
from app.core.config import settings


engine = create_engine(
    f"sqlite:///{settings.db_path}",
    connect_args={"check_same_thread": False, "timeout": 5.0},
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    """PRAGMA 是连接级的，每条新连接都要设，不能只在 init_db 里设一次。"""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


def init_db():
    import app.models  # noqa
    SQLModel.metadata.create_all(engine)
    _migrate()


# create_all 不会给已存在的表加列，这里补轻量迁移（老库升级用）。
_ADDED_COLUMNS = [
    ("tickets", "resolution", "TEXT NOT NULL DEFAULT ''"),
]


def _migrate():
    with engine.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            cols = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
            if cols and column not in cols:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def get_session():
    with Session(engine) as session:
        yield session
