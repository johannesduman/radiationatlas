"""
Pydantic schemas for the creator chat API (/api/v1/chat/*).
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


ChatSender = Literal["visitor", "owner", "system"]
AvailabilityMode = Literal["online", "quiet_hours", "away", "email_only"]


class ChatStatusResponse(BaseModel):
    """Public availability status shown in the floating chat widget."""

    mode: AvailabilityMode
    available_live: bool
    email_fallback_configured: bool
    quiet_start_hour: int
    quiet_end_hour: int
    timezone: str
    reply_timeout_minutes: int
    away_reason: Optional[str] = None


class ChatMessageRead(BaseModel):
    """Single message in a visitor conversation."""

    id: int
    sender: ChatSender
    body: str
    created_at: datetime


class ChatSessionRead(BaseModel):
    """Session state plus synchronized messages for the visitor browser."""

    session_id: str
    short_code: str
    visitor_email: Optional[str] = None
    status: ChatStatusResponse
    messages: list[ChatMessageRead]


class ChatSendMessageRequest(BaseModel):
    """Incoming visitor message from the floating chat widget."""

    session_id: Optional[str] = Field(default=None, min_length=16, max_length=64)
    body: str = Field(..., min_length=1, max_length=2000)
    locale: Literal["de", "en"] = "en"
    page_path: Optional[str] = Field(default=None, max_length=256)
    visitor_email: Optional[str] = Field(default=None, max_length=256)

    @field_validator("body")
    @classmethod
    def strip_and_require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message body must not be empty.")
        return cleaned

    @field_validator("visitor_email")
    @classmethod
    def normalize_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if "@" not in cleaned or any(ch in cleaned for ch in ("\r", "\n", " ")):
            raise ValueError("Invalid email address.")
        return cleaned


class ChatUpdateEmailRequest(BaseModel):
    """Optional visitor contact email saved on an existing chat session."""

    visitor_email: Optional[str] = Field(default=None, max_length=256)

    @field_validator("visitor_email")
    @classmethod
    def normalize_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if "@" not in cleaned or any(ch in cleaned for ch in ("\r", "\n", " ")):
            raise ValueError("Invalid email address.")
        return cleaned


class ChatSendMessageResponse(BaseModel):
    """Response after storing and dispatching a visitor message."""

    session_id: str
    short_code: str
    visitor_email: Optional[str] = None
    status: ChatStatusResponse
    message: ChatMessageRead
    system_notice: Optional[ChatMessageRead] = None
    emailed_immediately: bool = False
