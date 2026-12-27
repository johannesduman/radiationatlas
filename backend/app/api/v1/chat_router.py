"""
FastAPI router for the creator chat widget (/api/v1/chat/*).

Endpoints:
- GET   /chat/status                     -> Public availability status
- GET   /chat/sessions/{session_id}      -> Synchronize messages (optional ?after_id=)
- POST  /chat/messages                   -> Send a visitor message
- PATCH /chat/sessions/{session_id}/email -> Save optional visitor email on a session
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.chat.service import ChatRateLimitError, ChatService
from app.chat.store import ChatStore, DbChatStore, InMemoryChatStore
from app.chat.telegram import TelegramClient
from app.config import settings
from app.db import get_session_local
from app.schemas.chat import (
    ChatSendMessageRequest,
    ChatSendMessageResponse,
    ChatSessionRead,
    ChatStatusResponse,
    ChatUpdateEmailRequest,
)

router = APIRouter(prefix="/chat", tags=["chat"])

_default_chat_service: Optional[ChatService] = None


def build_default_chat_service() -> ChatService:
    """Create the default ChatService backed by PostgreSQL (or in-memory if no DB)."""
    session_local = get_session_local()
    store: ChatStore = (
        DbChatStore(session_local) if session_local is not None else InMemoryChatStore()
    )
    telegram = (
        TelegramClient(settings.telegram_bot_token.strip())
        if settings.telegram_bot_token.strip()
        else None
    )
    return ChatService(store=store, telegram=telegram, cfg=settings)


def get_chat_service() -> ChatService:
    """FastAPI dependency returning the process-wide ChatService singleton."""
    global _default_chat_service
    if _default_chat_service is None:
        _default_chat_service = build_default_chat_service()
    return _default_chat_service


def _client_rate_key(request: Request) -> str:
    """Build a non-persisted rate-limit key from the client IP so rotating session_id cannot bypass limits."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return f"ip:{forwarded}"
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"


@router.get("/status", response_model=ChatStatusResponse)
async def chat_status(service: ChatService = Depends(get_chat_service)):
    """Return current creator availability (online, quiet hours, away, or email-only)."""
    return service.get_status()


@router.get("/sessions/{session_id}", response_model=ChatSessionRead)
async def get_chat_session(
    session_id: str,
    after_id: Optional[int] = Query(default=None, ge=0),
    service: ChatService = Depends(get_chat_service),
):
    """Fetch messages for a visitor session, optionally incremental via after_id."""
    if len(session_id) < 16 or len(session_id) > 64:
        raise HTTPException(status_code=400, detail="Invalid session_id length.")
    session = service.get_session(session_id, after_id=after_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return session


@router.post("/messages", response_model=ChatSendMessageResponse)
async def send_chat_message(
    payload: ChatSendMessageRequest,
    request: Request,
    service: ChatService = Depends(get_chat_service),
):
    """Store a visitor message and forward it via Telegram or email fallback."""
    key = _client_rate_key(request)
    try:
        return await service.send_visitor_message(payload, client_key=key)
    except ChatRateLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


@router.patch("/sessions/{session_id}/email", response_model=ChatSessionRead)
async def update_chat_email(
    session_id: str,
    payload: ChatUpdateEmailRequest,
    request: Request,
    service: ChatService = Depends(get_chat_service),
):
    """Attach or clear an optional visitor email address on an existing chat session."""
    if len(session_id) < 16 or len(session_id) > 64:
        raise HTTPException(status_code=400, detail="Invalid session_id length.")
    key = _client_rate_key(request)
    try:
        session = await service.update_visitor_email(
            session_id, payload.visitor_email, client_key=key
        )
    except ChatRateLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    if session is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return session
