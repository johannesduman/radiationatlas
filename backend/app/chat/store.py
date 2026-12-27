"""
Persistence layer for the creator chat feature.

Provides an abstract ChatStore protocol with two implementations:
- InMemoryChatStore: used in unit tests and local dev without PostgreSQL.
- DbChatStore: backed by SQLAlchemy/PostgreSQL (chat_sessions, chat_messages, chat_state).
"""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Protocol

from sqlalchemy import delete, func, select
from sqlalchemy.orm import sessionmaker

from app.models.chat import ChatMessage, ChatSession, ChatState


@dataclass
class SessionRecord:
    id: str
    short_code: str
    locale: str
    visitor_email: Optional[str]
    page_path: Optional[str]
    created_at: datetime
    updated_at: datetime
    last_visitor_message_at: Optional[datetime]
    last_owner_reply_at: Optional[datetime]
    unanswered_since: Optional[datetime]
    email_escalated_at: Optional[datetime]
    telegram_topic_id: Optional[int] = None


@dataclass
class MessageRecord:
    id: int
    session_id: str
    sender: str
    body: str
    telegram_message_id: Optional[int]
    created_at: datetime


class ChatStore(Protocol):
    """Storage interface used by ChatService."""

    def get_or_create_session(
        self,
        session_id: Optional[str],
        locale: str,
        page_path: Optional[str],
        visitor_email: Optional[str],
        now: datetime,
    ) -> SessionRecord: ...

    def get_session(self, session_id: str) -> Optional[SessionRecord]: ...

    def find_session_by_short_code(self, short_code: str) -> Optional[SessionRecord]: ...

    def find_session_by_telegram_message_id(
        self, telegram_message_id: int
    ) -> Optional[SessionRecord]: ...

    def find_session_by_telegram_topic_id(
        self, telegram_topic_id: int
    ) -> Optional[SessionRecord]: ...

    def set_session_telegram_topic_id(
        self, session_id: str, telegram_topic_id: int
    ) -> None: ...

    def update_session_email(
        self, session_id: str, visitor_email: Optional[str], now: datetime
    ) -> Optional[SessionRecord]: ...

    def add_message(
        self,
        session_id: str,
        sender: str,
        body: str,
        now: datetime,
        telegram_message_id: Optional[int] = None,
    ) -> MessageRecord: ...

    def set_message_telegram_id(
        self, message_id: int, telegram_message_id: int
    ) -> None: ...

    def list_messages(
        self, session_id: str, after_id: Optional[int] = None
    ) -> list[MessageRecord]: ...

    def mark_visitor_message(self, session_id: str, now: datetime) -> SessionRecord: ...

    def mark_owner_reply(self, session_id: str, now: datetime) -> SessionRecord: ...

    def mark_email_escalated(self, session_id: str, now: datetime) -> SessionRecord: ...

    def list_due_escalations(self, cutoff: datetime) -> list[SessionRecord]: ...

    def count_unanswered_sessions(self) -> int: ...

    def delete_sessions_before(self, cutoff: datetime) -> int: ...

    def get_state(self, key: str) -> Optional[str]: ...

    def set_state(self, key: str, value: str, now: datetime) -> None: ...


def _new_session_id() -> str:
    """Generate a high-entropy, URL-safe visitor session identifier."""
    return secrets.token_hex(16)


def _derive_short_code(session_id: str) -> str:
    """Derive a compact 6-character code for human-readable Telegram tags."""
    cleaned = "".join(ch for ch in session_id.lower() if ch.isalnum())
    return (cleaned[:6] or secrets.token_hex(3)).lower()


class InMemoryChatStore:
    """Thread-safe in-memory chat store for tests and DB-less local development."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, SessionRecord] = {}
        self._messages: list[MessageRecord] = []
        self._state: dict[str, str] = {}
        self._next_msg_id = 1

    def get_or_create_session(
        self,
        session_id: Optional[str],
        locale: str,
        page_path: Optional[str],
        visitor_email: Optional[str],
        now: datetime,
    ) -> SessionRecord:
        with self._lock:
            sid = session_id or _new_session_id()
            existing = self._sessions.get(sid)
            if existing is not None:
                existing.locale = locale
                if page_path:
                    existing.page_path = page_path
                if visitor_email is not None:
                    existing.visitor_email = visitor_email
                existing.updated_at = now
                return existing

            record = SessionRecord(
                id=sid,
                short_code=_derive_short_code(sid),
                locale=locale,
                visitor_email=visitor_email,
                page_path=page_path,
                created_at=now,
                updated_at=now,
                last_visitor_message_at=None,
                last_owner_reply_at=None,
                unanswered_since=None,
                email_escalated_at=None,
            )
            self._sessions[sid] = record
            return record

    def get_session(self, session_id: str) -> Optional[SessionRecord]:
        with self._lock:
            return self._sessions.get(session_id)

    def find_session_by_short_code(self, short_code: str) -> Optional[SessionRecord]:
        target = short_code.lstrip("#").strip().lower()
        with self._lock:
            matches = [
                s for s in self._sessions.values() if s.short_code.lower() == target
            ]
            if not matches:
                return None
            matches.sort(key=lambda s: s.updated_at, reverse=True)
            return matches[0]

    def find_session_by_telegram_message_id(
        self, telegram_message_id: int
    ) -> Optional[SessionRecord]:
        with self._lock:
            for msg in reversed(self._messages):
                if msg.telegram_message_id == telegram_message_id:
                    return self._sessions.get(msg.session_id)
            return None

    def find_session_by_telegram_topic_id(
        self, telegram_topic_id: int
    ) -> Optional[SessionRecord]:
        with self._lock:
            for session in self._sessions.values():
                if session.telegram_topic_id == telegram_topic_id:
                    return session
            return None

    def set_session_telegram_topic_id(
        self, session_id: str, telegram_topic_id: int
    ) -> None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is not None:
                session.telegram_topic_id = telegram_topic_id

    def update_session_email(
        self, session_id: str, visitor_email: Optional[str], now: datetime
    ) -> Optional[SessionRecord]:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            session.visitor_email = visitor_email
            session.updated_at = now
            return session

    def add_message(
        self,
        session_id: str,
        sender: str,
        body: str,
        now: datetime,
        telegram_message_id: Optional[int] = None,
    ) -> MessageRecord:
        with self._lock:
            msg = MessageRecord(
                id=self._next_msg_id,
                session_id=session_id,
                sender=sender,
                body=body,
                telegram_message_id=telegram_message_id,
                created_at=now,
            )
            self._next_msg_id += 1
            self._messages.append(msg)
            return msg

    def set_message_telegram_id(
        self, message_id: int, telegram_message_id: int
    ) -> None:
        with self._lock:
            for msg in self._messages:
                if msg.id == message_id:
                    msg.telegram_message_id = telegram_message_id
                    return

    def list_messages(
        self, session_id: str, after_id: Optional[int] = None
    ) -> list[MessageRecord]:
        with self._lock:
            return [
                m
                for m in self._messages
                if m.session_id == session_id
                and (after_id is None or m.id > after_id)
            ]

    def mark_visitor_message(self, session_id: str, now: datetime) -> SessionRecord:
        with self._lock:
            session = self._sessions[session_id]
            session.last_visitor_message_at = now
            session.updated_at = now
            if session.unanswered_since is None:
                session.unanswered_since = now
                session.email_escalated_at = None
            return session

    def mark_owner_reply(self, session_id: str, now: datetime) -> SessionRecord:
        with self._lock:
            session = self._sessions[session_id]
            session.last_owner_reply_at = now
            session.updated_at = now
            session.unanswered_since = None
            session.email_escalated_at = None
            return session

    def mark_email_escalated(self, session_id: str, now: datetime) -> SessionRecord:
        with self._lock:
            session = self._sessions[session_id]
            session.email_escalated_at = now
            session.updated_at = now
            return session

    def list_due_escalations(self, cutoff: datetime) -> list[SessionRecord]:
        with self._lock:
            return [
                s
                for s in self._sessions.values()
                if s.unanswered_since is not None
                and s.email_escalated_at is None
                and s.unanswered_since <= cutoff
            ]

    def count_unanswered_sessions(self) -> int:
        with self._lock:
            return sum(
                1 for s in self._sessions.values() if s.unanswered_since is not None
            )

    def delete_sessions_before(self, cutoff: datetime) -> int:
        with self._lock:
            old = {k for k, s in self._sessions.items() if s.updated_at < cutoff}
            for key in old:
                del self._sessions[key]
            self._messages = [m for m in self._messages if m.session_id not in old]
            return len(old)

    def get_state(self, key: str) -> Optional[str]:
        with self._lock:
            return self._state.get(key)

    def set_state(self, key: str, value: str, now: datetime) -> None:
        with self._lock:
            self._state[key] = value


def _to_session_record(row: ChatSession) -> SessionRecord:
    return SessionRecord(
        id=row.id,
        short_code=row.short_code,
        locale=row.locale,
        visitor_email=row.visitor_email,
        page_path=row.page_path,
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_visitor_message_at=row.last_visitor_message_at,
        last_owner_reply_at=row.last_owner_reply_at,
        unanswered_since=row.unanswered_since,
        email_escalated_at=row.email_escalated_at,
        telegram_topic_id=(
            int(row.telegram_topic_id)
            if row.telegram_topic_id is not None
            else None
        ),
    )


def _to_message_record(row: ChatMessage) -> MessageRecord:
    return MessageRecord(
        id=int(row.id),
        session_id=row.session_id,
        sender=row.sender,
        body=row.body,
        telegram_message_id=(
            int(row.telegram_message_id)
            if row.telegram_message_id is not None
            else None
        ),
        created_at=row.created_at,
    )


class DbChatStore:
    """PostgreSQL-backed chat store using a SQLAlchemy sessionmaker."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._session_factory = session_factory

    def get_or_create_session(
        self,
        session_id: Optional[str],
        locale: str,
        page_path: Optional[str],
        visitor_email: Optional[str],
        now: datetime,
    ) -> SessionRecord:
        sid = session_id or _new_session_id()
        with self._session_factory() as db:
            row = db.get(ChatSession, sid)
            if row is None:
                row = ChatSession(
                    id=sid,
                    short_code=_derive_short_code(sid),
                    locale=locale,
                    visitor_email=visitor_email,
                    page_path=page_path,
                    created_at=now,
                    updated_at=now,
                )
                db.add(row)
            else:
                row.locale = locale
                if page_path:
                    row.page_path = page_path
                if visitor_email is not None:
                    row.visitor_email = visitor_email
                row.updated_at = now
            db.commit()
            db.refresh(row)
            return _to_session_record(row)

    def get_session(self, session_id: str) -> Optional[SessionRecord]:
        with self._session_factory() as db:
            row = db.get(ChatSession, session_id)
            return _to_session_record(row) if row is not None else None

    def find_session_by_short_code(self, short_code: str) -> Optional[SessionRecord]:
        target = short_code.lstrip("#").strip().lower()
        with self._session_factory() as db:
            stmt = (
                select(ChatSession)
                .where(func.lower(ChatSession.short_code) == target)
                .order_by(ChatSession.updated_at.desc())
                .limit(1)
            )
            row = db.scalars(stmt).first()
            return _to_session_record(row) if row is not None else None

    def find_session_by_telegram_message_id(
        self, telegram_message_id: int
    ) -> Optional[SessionRecord]:
        with self._session_factory() as db:
            stmt = (
                select(ChatMessage)
                .where(ChatMessage.telegram_message_id == telegram_message_id)
                .order_by(ChatMessage.id.desc())
                .limit(1)
            )
            msg = db.scalars(stmt).first()
            if msg is None:
                return None
            row = db.get(ChatSession, msg.session_id)
            return _to_session_record(row) if row is not None else None

    def find_session_by_telegram_topic_id(
        self, telegram_topic_id: int
    ) -> Optional[SessionRecord]:
        with self._session_factory() as db:
            stmt = (
                select(ChatSession)
                .where(ChatSession.telegram_topic_id == telegram_topic_id)
                .order_by(ChatSession.updated_at.desc())
                .limit(1)
            )
            row = db.scalars(stmt).first()
            return _to_session_record(row) if row is not None else None

    def set_session_telegram_topic_id(
        self, session_id: str, telegram_topic_id: int
    ) -> None:
        with self._session_factory() as db:
            row = db.get(ChatSession, session_id)
            if row is not None:
                row.telegram_topic_id = telegram_topic_id
                db.commit()

    def update_session_email(
        self, session_id: str, visitor_email: Optional[str], now: datetime
    ) -> Optional[SessionRecord]:
        with self._session_factory() as db:
            row = db.get(ChatSession, session_id)
            if row is None:
                return None
            row.visitor_email = visitor_email
            row.updated_at = now
            db.commit()
            db.refresh(row)
            return _to_session_record(row)

    def add_message(
        self,
        session_id: str,
        sender: str,
        body: str,
        now: datetime,
        telegram_message_id: Optional[int] = None,
    ) -> MessageRecord:
        with self._session_factory() as db:
            row = ChatMessage(
                session_id=session_id,
                sender=sender,
                body=body,
                telegram_message_id=telegram_message_id,
                created_at=now,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _to_message_record(row)

    def set_message_telegram_id(
        self, message_id: int, telegram_message_id: int
    ) -> None:
        with self._session_factory() as db:
            row = db.get(ChatMessage, message_id)
            if row is not None:
                row.telegram_message_id = telegram_message_id
                db.commit()

    def list_messages(
        self, session_id: str, after_id: Optional[int] = None
    ) -> list[MessageRecord]:
        with self._session_factory() as db:
            stmt = select(ChatMessage).where(ChatMessage.session_id == session_id)
            if after_id is not None:
                stmt = stmt.where(ChatMessage.id > after_id)
            stmt = stmt.order_by(ChatMessage.id.asc())
            return [_to_message_record(r) for r in db.scalars(stmt).all()]

    def mark_visitor_message(self, session_id: str, now: datetime) -> SessionRecord:
        with self._session_factory() as db:
            row = db.get(ChatSession, session_id)
            if row is None:
                raise KeyError(f"Unknown chat session {session_id}")
            row.last_visitor_message_at = now
            row.updated_at = now
            if row.unanswered_since is None:
                row.unanswered_since = now
                row.email_escalated_at = None
            db.commit()
            db.refresh(row)
            return _to_session_record(row)

    def mark_owner_reply(self, session_id: str, now: datetime) -> SessionRecord:
        with self._session_factory() as db:
            row = db.get(ChatSession, session_id)
            if row is None:
                raise KeyError(f"Unknown chat session {session_id}")
            row.last_owner_reply_at = now
            row.updated_at = now
            row.unanswered_since = None
            row.email_escalated_at = None
            db.commit()
            db.refresh(row)
            return _to_session_record(row)

    def mark_email_escalated(self, session_id: str, now: datetime) -> SessionRecord:
        with self._session_factory() as db:
            row = db.get(ChatSession, session_id)
            if row is None:
                raise KeyError(f"Unknown chat session {session_id}")
            row.email_escalated_at = now
            row.updated_at = now
            db.commit()
            db.refresh(row)
            return _to_session_record(row)

    def list_due_escalations(self, cutoff: datetime) -> list[SessionRecord]:
        with self._session_factory() as db:
            stmt = select(ChatSession).where(
                ChatSession.unanswered_since.is_not(None),
                ChatSession.email_escalated_at.is_(None),
                ChatSession.unanswered_since <= cutoff,
            )
            return [_to_session_record(r) for r in db.scalars(stmt).all()]

    def count_unanswered_sessions(self) -> int:
        with self._session_factory() as db:
            stmt = select(func.count(ChatSession.id)).where(
                ChatSession.unanswered_since.is_not(None)
            )
            return int(db.scalar(stmt) or 0)

    def delete_sessions_before(self, cutoff: datetime) -> int:
        # Messages go with their session (ON DELETE CASCADE).
        with self._session_factory() as db:
            result = db.execute(delete(ChatSession).where(ChatSession.updated_at < cutoff))
            db.commit()
            return int(result.rowcount or 0)

    def get_state(self, key: str) -> Optional[str]:
        with self._session_factory() as db:
            row = db.get(ChatState, key)
            return row.value if row is not None else None

    def set_state(self, key: str, value: str, now: datetime) -> None:
        with self._session_factory() as db:
            row = db.get(ChatState, key)
            if row is None:
                db.add(ChatState(key=key, value=value, updated_at=now))
            else:
                row.value = value
                row.updated_at = now
            db.commit()
