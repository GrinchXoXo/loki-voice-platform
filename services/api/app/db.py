from __future__ import annotations

import time
import uuid

from sqlalchemy import Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    balance_seconds: Mapped[int] = mapped_column(Integer, default=0)
    signup_client: Mapped[str | None] = mapped_column(String(16), nullable=True)


class StreamSession(Base):
    __tablename__ = "stream_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    voice_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="issued")  # issued | ended
    allowed_seconds: Mapped[int] = mapped_column(Integer)
    charged_seconds: Mapped[int] = mapped_column(Integer, default=0)
    client: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[int] = mapped_column(Integer, default=lambda: int(time.time()))
    ended_at: Mapped[int | None] = mapped_column(Integer, nullable=True)


def make_sessionmaker(url: str) -> sessionmaker[Session]:
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)  # production uses Alembic migrations; see docs/operations/runbook.md
    return sessionmaker(engine, expire_on_commit=False)


def active_session(db: Session, user_id: str) -> StreamSession | None:
    return db.scalar(select(StreamSession).where(StreamSession.user_id == user_id, StreamSession.status == "issued"))
