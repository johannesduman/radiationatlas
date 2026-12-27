"""
ORM models for the creator chat widget (Telegram sync + email fallback).

Tables:
- chat_sessions: One session per visitor browser (persisted via localStorage ID).
- chat_messages: Individual messages (visitor, owner, system notices) and
  their linked Telegram message IDs for reply routing.
- chat_state: Persistent key-value state for manual away mode and Telegram
  getUpdates offset across backend restarts.
"""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
)

from app.models.source import Base


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String(64), primary_key=True)
    short_code = Column(String(16), nullable=False, index=True)
    locale = Column(String(8), nullable=False, server_default="en")
    visitor_email = Column(String(256))
    page_path = Column(String(256))
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    last_visitor_message_at = Column(DateTime(timezone=True))
    last_owner_reply_at = Column(DateTime(timezone=True))
    unanswered_since = Column(DateTime(timezone=True))
    email_escalated_at = Column(DateTime(timezone=True))
    telegram_topic_id = Column(BigInteger, index=True)

    __table_args__ = (
        Index("idx_chat_sessions_unanswered", "unanswered_since", "email_escalated_at"),
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(
        String(64),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender = Column(String(16), nullable=False)
    body = Column(Text, nullable=False)
    telegram_message_id = Column(BigInteger)
    created_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "sender IN ('visitor', 'owner', 'system')",
            name="ck_chat_messages_sender",
        ),
        Index("idx_chat_messages_session_id_id", "session_id", "id"),
        Index("idx_chat_messages_telegram_id", "telegram_message_id"),
    )


class ChatState(Base):
    __tablename__ = "chat_state"

    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
