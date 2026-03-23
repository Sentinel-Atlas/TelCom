from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    desc,
    func,
)
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


class SettingsModel(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    telegram_bot_token: Mapped[str] = mapped_column(Text, default="")
    telegram_user_id: Mapped[str] = mapped_column(Text, default="")
    ai_provider: Mapped[str] = mapped_column(String(50), default="groq")
    ai_api_key: Mapped[str] = mapped_column(Text, default="")
    ai_model: Mapped[str] = mapped_column(String(120), default="llama3-8b-8192")
    auto_notify: Mapped[bool] = mapped_column(Boolean, default=True)
    ollama_host: Mapped[str] = mapped_column(String(255), default="http://localhost:11434")


class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(255), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    date_added: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_scanned: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("channel_username", "message_id", name="uq_channel_message"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_username: Mapped[str] = mapped_column(String(255), index=True)
    message_id: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text, default="")
    media_caption: Mapped[str] = mapped_column(Text, default="")
    has_media: Mapped[bool] = mapped_column(Boolean, default=False)
    media_type: Mapped[str] = mapped_column(String(50), default="")
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    time_range_hours: Mapped[int] = mapped_column(Integer, default=24)
    channels_scope: Mapped[str] = mapped_column(Text, default="[]")
    summary_text: Mapped[str] = mapped_column(Text, default="")
    trigger: Mapped[str] = mapped_column(String(50), default="manual")


class SearchLog(Base):
    __tablename__ = "search_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    keyword: Mapped[str] = mapped_column(String(255), index=True)
    searched_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    summary_text: Mapped[str] = mapped_column(Text, default="")


db_path = Path("data")
db_path.mkdir(parents=True, exist_ok=True)
engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    existing = get_settings()
    if not existing:
        save_settings(
            {
                "telegram_bot_token": settings.telegram_bot_token,
                "telegram_user_id": settings.telegram_user_id,
                "ai_provider": settings.ai_provider,
                "ai_api_key": settings.ai_api_key,
                "ai_model": settings.ai_model,
                "auto_notify": settings.auto_notify,
                "ollama_host": settings.ollama_host,
            }
        )


@contextmanager
def session_scope() -> Session:
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        logger.exception("Database operation failed")
        raise
    finally:
        session.close()


def _to_dict(model: Any) -> dict[str, Any]:
    if model is None:
        return {}
    result: dict[str, Any] = {}
    for column in model.__table__.columns:
        value = getattr(model, column.name)
        if isinstance(value, datetime):
            value = value.isoformat()
        result[column.name] = value
    return result


def get_settings() -> dict[str, Any]:
    with session_scope() as session:
        data = session.query(SettingsModel).filter(SettingsModel.id == 1).first()
        return _to_dict(data)


def save_settings(data: dict[str, Any]) -> dict[str, Any]:
    with session_scope() as session:
        row = session.query(SettingsModel).filter(SettingsModel.id == 1).first()
        if not row:
            row = SettingsModel(id=1)
            session.add(row)
        for key, value in data.items():
            if hasattr(row, key):
                setattr(row, key, value)
        session.flush()
        return _to_dict(row)


def add_channel(username: str) -> dict[str, Any]:
    clean_username = username.strip()
    if not clean_username.startswith("@"):
        clean_username = f"@{clean_username}"

    with session_scope() as session:
        channel = Channel(
            username=clean_username,
            display_name=clean_username,
            is_active=True,
            date_added=datetime.now(timezone.utc),
        )
        session.add(channel)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            existing = session.query(Channel).filter(Channel.username == clean_username).first()
            return _to_dict(existing)
        return _to_dict(channel)


def remove_channel(username: str) -> bool:
    with session_scope() as session:
        channel = session.query(Channel).filter(Channel.username == username).first()
        if not channel:
            return False
        session.delete(channel)
        return True


def list_channels(active_only: bool = False) -> list[dict[str, Any]]:
    with session_scope() as session:
        query = session.query(Channel)
        if active_only:
            query = query.filter(Channel.is_active.is_(True))
        rows = query.order_by(Channel.date_added.desc()).all()
        return [_to_dict(row) for row in rows]


def toggle_channel(username: str, status: bool) -> bool:
    with session_scope() as session:
        row = session.query(Channel).filter(Channel.username == username).first()
        if not row:
            return False
        row.is_active = status
        return True


def update_channel_last_scanned(username: str, scanned_at: datetime) -> None:
    with session_scope() as session:
        row = session.query(Channel).filter(Channel.username == username).first()
        if row:
            row.last_scanned = scanned_at


def save_messages(messages: list[dict[str, Any]]) -> int:
    with session_scope() as session:
        rows = [
            {
                "channel_username": item["channel_username"],
                "message_id": item["message_id"],
                "text": item.get("text", ""),
                "media_caption": item.get("media_caption", ""),
                "has_media": item.get("has_media", False),
                "media_type": item.get("media_type", ""),
                "timestamp": item["timestamp"],
                "fetched_at": datetime.now(timezone.utc),
            }
            for item in messages
        ]
        if not rows:
            return 0
        stmt = sqlite_insert(Message).values(rows)
        stmt = stmt.prefix_with("OR IGNORE")
        result = session.execute(stmt)
        return int(result.rowcount or 0)


def get_messages_since(hours: int) -> list[dict[str, Any]]:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    with session_scope() as session:
        rows = (
            session.query(Message)
            .filter(Message.timestamp >= since)
            .order_by(desc(Message.timestamp))
            .all()
        )
        return [_to_dict(r) for r in rows]


def get_messages_since_for_channel(username: str, since: datetime) -> list[dict[str, Any]]:
    with session_scope() as session:
        rows = (
            session.query(Message)
            .filter(Message.channel_username == username, Message.timestamp > since)
            .order_by(Message.timestamp.asc())
            .all()
        )
        return [_to_dict(r) for r in rows]


def search_messages(keyword: str) -> list[dict[str, Any]]:
    query = f"%{keyword.strip()}%"
    with session_scope() as session:
        rows = (
            session.query(Message)
            .filter((Message.text.ilike(query)) | (Message.media_caption.ilike(query)))
            .order_by(desc(Message.timestamp))
            .limit(200)
            .all()
        )
        return [_to_dict(r) for r in rows]


def save_summary(summary: dict[str, Any]) -> dict[str, Any]:
    with session_scope() as session:
        model = Summary(
            created_at=datetime.now(timezone.utc),
            time_range_hours=summary.get("time_range_hours", 24),
            channels_scope=json.dumps(summary.get("channels_scope", []), ensure_ascii=False),
            summary_text=summary.get("summary_text", ""),
            trigger=summary.get("trigger", "manual"),
        )
        session.add(model)
        session.flush()
        return _to_dict(model)


def get_recent_summaries(limit: int = 20) -> list[dict[str, Any]]:
    with session_scope() as session:
        rows = session.query(Summary).order_by(desc(Summary.created_at)).limit(limit).all()
        return [_to_dict(r) for r in rows]


def log_search(keyword: str, result_count: int, summary_text: str) -> None:
    with session_scope() as session:
        row = SearchLog(
            keyword=keyword,
            searched_at=datetime.now(timezone.utc),
            result_count=result_count,
            summary_text=summary_text,
        )
        session.add(row)


def get_status_counts() -> dict[str, Any]:
    with session_scope() as session:
        total_channels = session.query(func.count(Channel.id)).scalar() or 0
        active_channels = (
            session.query(func.count(Channel.id)).filter(Channel.is_active.is_(True)).scalar() or 0
        )
        total_messages = session.query(func.count(Message.id)).scalar() or 0
        last_scan = session.query(func.max(Channel.last_scanned)).scalar()
        return {
            "channels_total": total_channels,
            "channels_active": active_channels,
            "messages_total": total_messages,
            "last_scan": last_scan.isoformat() if last_scan else None,
        }
