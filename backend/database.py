"""
Database engine and session management.
"""
from sqlmodel import SQLModel, create_engine, Session
from typing import Generator
from config import DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)


def init_db():
    """Create all tables if they don't exist."""
    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency for database sessions."""
    with Session(engine) as session:
        yield session


def get_sync_session() -> Session:
    """Get a session for use outside of FastAPI (e.g., in agents)."""
    return Session(engine)
