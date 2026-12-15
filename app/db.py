from sqlmodel import create_engine, Session, SQLModel
from app.core.config import settings


engine = create_engine(
    f"sqlite:///{settings.db_path}",
    connect_args={"check_same_thread": False},
)


def init_db():
    import app.models  # noqa
    SQLModel.metadata.create_all(engine)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL;")
        conn.exec_driver_sql("PRAGMA foreign_keys=ON;")
        conn.exec_driver_sql("PRAGMA busy_timeout=5000;")
        conn.commit()


def get_session():
    with Session(engine) as session:
        yield session
