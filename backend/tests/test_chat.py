"""
Tests for the creator chat bridge (Telegram sync, quiet hours, /away, timeout email fallback).

All tests run without live PostgreSQL, SMTP, or Telegram network access by injecting
InMemoryChatStore, a recording FakeTelegramTransport, and a recording email sender.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import pytest
from fastapi.testclient import TestClient

from app.api.v1.chat_router import get_chat_service
from app.chat.service import ChatService, is_quiet_hours
from app.chat.store import InMemoryChatStore
from app.config import Settings
from app.main import app
from app.schemas.chat import ChatSendMessageRequest


class FakeTelegram:
    """In-memory Telegram transport recording outbound messages and forum topics."""

    def __init__(self, fail_sends: bool = False) -> None:
        self.sent: list[dict[str, Any]] = []
        self.topics_created: list[dict[str, Any]] = []
        self.topics_closed: list[dict[str, Any]] = []
        self.fail_sends = fail_sends
        self._next_id = 500
        self._next_topic_id = 100

    async def send_message(
        self,
        chat_id: str,
        text: str,
        disable_notification: bool = False,
        message_thread_id: Optional[int] = None,
    ) -> Optional[int]:
        if self.fail_sends:
            return None
        msg_id = self._next_id
        self._next_id += 1
        self.sent.append(
            {
                "message_id": msg_id,
                "chat_id": chat_id,
                "text": text,
                "disable_notification": disable_notification,
                "message_thread_id": message_thread_id,
            }
        )
        return msg_id

    async def create_forum_topic(
        self,
        chat_id: str,
        name: str,
    ) -> Optional[int]:
        if self.fail_sends:
            return None
        topic_id = self._next_topic_id
        self._next_topic_id += 1
        self.topics_created.append(
            {"chat_id": chat_id, "name": name, "message_thread_id": topic_id}
        )
        return topic_id

    async def close_forum_topic(
        self,
        chat_id: str,
        message_thread_id: int,
    ) -> bool:
        self.topics_closed.append(
            {"chat_id": chat_id, "message_thread_id": message_thread_id}
        )
        return True

    async def get_updates(
        self, offset: Optional[int] = None, timeout_sec: int = 25
    ) -> list[dict[str, Any]]:
        return []


def _make_settings(**overrides: Any) -> Settings:
    defaults = dict(
        telegram_bot_token="123456:fake-token",
        telegram_owner_chat_id="999001",
        chat_timezone="Europe/Berlin",
        chat_quiet_start_hour=22,
        chat_quiet_end_hour=8,
        chat_reply_timeout_sec=600,
        smtp_host="smtp.example.org",
        smtp_port=465,
        smtp_user="bot@example.org",
        smtp_password="secret",
        alert_recipients="owner@example.org",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _make_service(
    now_utc: datetime,
    fail_telegram: bool = False,
    **cfg_overrides: Any,
):
    store = InMemoryChatStore()
    telegram = FakeTelegram(fail_sends=fail_telegram)
    emails: list[dict[str, Any]] = []
    current_time = [now_utc]

    def fake_email(
        subject: str, body: str, recipient: str, reply_to: Optional[str]
    ) -> bool:
        emails.append(
            {
                "subject": subject,
                "body": body,
                "recipient": recipient,
                "reply_to": reply_to,
            }
        )
        return True

    cfg = _make_settings(**cfg_overrides)
    service = ChatService(
        store=store,
        telegram=telegram,
        email_sender=fake_email,
        cfg=cfg,
        clock=lambda: current_time[0],
    )
    return service, store, telegram, emails, current_time


def test_quiet_hours_berlin_timezone():
    cfg = _make_settings(chat_quiet_start_hour=22, chat_quiet_end_hour=8)
    # 12:00 UTC in December = 13:00 CET (daytime -> not quiet)
    day_utc = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    assert is_quiet_hours(day_utc, cfg) is False

    # 21:30 UTC in December = 22:30 CET (night -> quiet)
    late_utc = datetime(2026, 12, 27, 21, 30, tzinfo=timezone.utc)
    assert is_quiet_hours(late_utc, cfg) is True

    # 06:30 UTC in December = 07:30 CET (early morning -> quiet)
    early_utc = datetime(2026, 12, 27, 6, 30, tzinfo=timezone.utc)
    assert is_quiet_hours(early_utc, cfg) is True

    # 07:00 UTC in December = 08:00 CET (end of quiet hours -> not quiet)
    morning_utc = datetime(2026, 12, 27, 7, 0, tzinfo=timezone.utc)
    assert is_quiet_hours(morning_utc, cfg) is False

    # Equal start and end disables quiet hours
    disabled = _make_settings(chat_quiet_start_hour=0, chat_quiet_end_hour=0)
    assert is_quiet_hours(late_utc, disabled) is False


@pytest.mark.asyncio
async def test_live_message_and_telegram_reply_sync():
    # 13:00 CET (online)
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    service, _, telegram, emails, current_time = _make_service(now)

    res = await service.send_visitor_message(
        ChatSendMessageRequest(
            body="Hello from Berlin!",
            locale="en",
            page_path="/",
        )
    )
    assert res.status.mode == "online"
    assert res.emailed_immediately is False
    assert res.system_notice is None
    assert len(emails) == 0
    assert len(telegram.sent) == 1
    assert telegram.sent[0]["disable_notification"] is False
    assert "Hello from Berlin!" in telegram.sent[0]["text"]
    forwarded_tg_id = telegram.sent[0]["message_id"]

    # Unauthorized Telegram chat ID must be ignored
    ignored = await service.handle_telegram_update(
        {
            "update_id": 1,
            "message": {
                "message_id": 700,
                "chat": {"id": 111111},
                "text": "Spoofed reply",
                "reply_to_message": {"message_id": forwarded_tg_id},
            },
        }
    )
    assert ignored is False

    # Owner replies directly to the forwarded Telegram message
    current_time[0] = now + timedelta(minutes=2)
    handled = await service.handle_telegram_update(
        {
            "update_id": 2,
            "message": {
                "message_id": 701,
                "chat": {"id": 999001},
                "text": "Hi! Thanks for visiting RadiationAtlas.",
                "reply_to_message": {"message_id": forwarded_tg_id},
            },
        }
    )
    assert handled is True

    # Visitor polls incrementally with after_id and receives the owner reply
    synced = service.get_session(res.session_id, after_id=res.message.id)
    assert synced is not None
    assert len(synced.messages) == 1
    assert synced.messages[0].sender == "owner"
    assert synced.messages[0].body == "Hi! Thanks for visiting RadiationAtlas."

    # Since owner replied, advancing 15 minutes must NOT trigger email escalation
    current_time[0] = now + timedelta(minutes=20)
    escalated = await service.escalate_timed_out_sessions()
    assert escalated == 0
    assert len(emails) == 0


@pytest.mark.asyncio
async def test_owner_reply_by_short_code_and_commands():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    service, _, telegram, emails, current_time = _make_service(now)

    res = await service.send_visitor_message(
        ChatSendMessageRequest(body="Quick question", locale="de")
    )

    # Reply using #<short_code> prefix
    await service.handle_telegram_update(
        {
            "update_id": 10,
            "message": {
                "message_id": 800,
                "chat": {"id": 999001},
                "text": f"#{res.short_code} Klar, frag einfach!",
            },
        }
    )
    session = service.get_session(res.session_id)
    assert session is not None
    assert any(
        m.sender == "owner" and m.body == "Klar, frag einfach!"
        for m in session.messages
    )

    # Toggle manual /away with a reason
    await service.handle_telegram_update(
        {
            "update_id": 11,
            "message": {
                "message_id": 801,
                "chat": {"id": 999001},
                "text": "/away On a train",
            },
        }
    )
    status = service.get_status()
    assert status.mode == "away"
    assert status.available_live is False
    assert status.away_reason == "On a train"

    # Visitor message while away goes straight to email + localized German notice
    res2 = await service.send_visitor_message(
        ChatSendMessageRequest(
            session_id=res.session_id,
            body="Bist du später wieder da?",
            locale="de",
            visitor_email="visitor@example.net",
        )
    )
    assert res2.emailed_immediately is True
    assert res2.system_notice is not None
    assert "On a train" in res2.system_notice.body
    assert "E-Mail" in res2.system_notice.body
    assert len(emails) == 1
    assert emails[0]["recipient"] == "owner@example.org"
    assert emails[0]["reply_to"] == "visitor@example.net"

    # /online restores live mode
    await service.handle_telegram_update(
        {
            "update_id": 12,
            "message": {
                "message_id": 802,
                "chat": {"id": 999001},
                "text": "/online",
            },
        }
    )
    assert service.get_status().mode == "online"


@pytest.mark.asyncio
async def test_quiet_hours_sends_email_and_silent_telegram_copy():
    # 22:30 UTC in December = 23:30 CET (quiet hours)
    night = datetime(2026, 12, 27, 22, 30, tzinfo=timezone.utc)
    service, _, telegram, emails, _ = _make_service(night)

    res = await service.send_visitor_message(
        ChatSendMessageRequest(body="Late night feedback", locale="en")
    )
    assert res.status.mode == "quiet_hours"
    assert res.emailed_immediately is True
    assert res.system_notice is not None
    assert "quiet hours" in res.system_notice.body.lower()
    assert len(emails) == 1
    assert "Late night feedback" in emails[0]["body"]
    # Silent Telegram copy so the owner still sees it in the morning
    assert len(telegram.sent) == 1
    assert telegram.sent[0]["disable_notification"] is True


@pytest.mark.asyncio
async def test_timeout_escalation_after_ten_minutes():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    service, _, telegram, emails, current_time = _make_service(now)

    res = await service.send_visitor_message(
        ChatSendMessageRequest(
            body="Anyone there?",
            locale="de",
            visitor_email="reader@example.org",
        )
    )
    assert len(emails) == 0

    # After 9 minutes: not yet escalated
    current_time[0] = now + timedelta(minutes=9)
    assert await service.escalate_timed_out_sessions() == 0
    assert len(emails) == 0

    # After 10 minutes: escalated once via email + German notice added
    current_time[0] = now + timedelta(minutes=10, seconds=1)
    assert await service.escalate_timed_out_sessions() == 1
    assert len(emails) == 1
    assert "Anyone there?" in emails[0]["body"]
    assert emails[0]["reply_to"] == "reader@example.org"

    session = service.get_session(res.session_id)
    assert session is not None
    assert any(
        m.sender == "system" and "10 Minuten" in m.body for m in session.messages
    )

    # Running escalation again must NOT send duplicate emails
    current_time[0] = now + timedelta(minutes=25)
    assert await service.escalate_timed_out_sessions() == 0
    assert len(emails) == 1


@pytest.mark.asyncio
async def test_telegram_outage_falls_back_to_email():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    service, _, _, emails, _ = _make_service(now, fail_telegram=True)

    res = await service.send_visitor_message(
        ChatSendMessageRequest(body="Urgent bug report", locale="en")
    )
    assert res.emailed_immediately is True
    assert res.system_notice is not None
    assert len(emails) == 1
    assert "Urgent bug report" in emails[0]["body"]


def test_chat_http_endpoints_and_rate_limit():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    service, _, _, _, _ = _make_service(now)
    app.dependency_overrides[get_chat_service] = lambda: service

    try:
        client = TestClient(app)

        # GET /status returns availability and Cache-Control: no-store
        r_status = client.get("/api/v1/chat/status")
        assert r_status.status_code == 200
        assert r_status.headers["cache-control"] == "no-store"
        assert r_status.json()["mode"] == "online"

        # POST /messages creates a session and returns the message
        r_send = client.post(
            "/api/v1/chat/messages",
            json={"body": "Test HTTP message", "locale": "de", "page_path": "/de/"},
        )
        assert r_send.status_code == 200
        data = r_send.json()
        sid = data["session_id"]
        assert data["message"]["body"] == "Test HTTP message"

        # PATCH /sessions/{id}/email saves visitor contact email
        r_email = client.patch(
            f"/api/v1/chat/sessions/{sid}/email",
            json={"visitor_email": "hello@example.org"},
        )
        assert r_email.status_code == 200
        assert r_email.json()["visitor_email"] == "hello@example.org"

        # GET /sessions/{id} returns full history
        r_get = client.get(f"/api/v1/chat/sessions/{sid}")
        assert r_get.status_code == 200
        assert len(r_get.json()["messages"]) == 1

        # Rate limit triggers 429 on 11th write (1 POST + 1 email PATCH + 8 POST = 10 allowed)
        for i in range(8):
            ok = client.post(
                "/api/v1/chat/messages",
                json={"session_id": sid, "body": f"msg {i}", "locale": "en"},
            )
            assert ok.status_code == 200

        blocked = client.post(
            "/api/v1/chat/messages",
            json={"session_id": sid, "body": "one too many", "locale": "en"},
        )
        assert blocked.status_code == 429
    finally:
        app.dependency_overrides.pop(get_chat_service, None)


@pytest.mark.asyncio
async def test_forum_supergroup_creates_separate_topic_per_inquiry():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    group_id = "-1001234567890"
    service, _, telegram, emails, current_time = _make_service(
        now, telegram_owner_chat_id=group_id
    )

    # Visitor A sends two messages -> exactly ONE topic created and reused
    res_a1 = await service.send_visitor_message(
        ChatSendMessageRequest(body="Hi, visitor A here", locale="de", page_path="/de/")
    )
    await service.send_visitor_message(
        ChatSendMessageRequest(
            session_id=res_a1.session_id,
            body="Second message from A",
            locale="de",
            page_path="/de/",
        )
    )

    # Visitor B starts a new inquiry -> gets a SEPARATE topic
    res_b = await service.send_visitor_message(
        ChatSendMessageRequest(body="Hi, visitor B here", locale="en", page_path="/sources")
    )

    assert len(telegram.topics_created) == 2
    topic_a = telegram.topics_created[0]["message_thread_id"]
    topic_b = telegram.topics_created[1]["message_thread_id"]
    assert topic_a != topic_b
    assert telegram.sent[0]["message_thread_id"] == topic_a
    assert telegram.sent[1]["message_thread_id"] == topic_a
    assert telegram.sent[2]["message_thread_id"] == topic_b

    # Bot's own messages in the group must be ignored
    bot_ignored = await service.handle_telegram_update(
        {
            "update_id": 20,
            "message": {
                "message_id": 900,
                "from": {"id": 123, "is_bot": True},
                "chat": {"id": int(group_id)},
                "message_thread_id": topic_a,
                "text": "Echo from bot",
            },
        }
    )
    assert bot_ignored is False

    # Owner simply types inside topic A (no reply_to_message, no #code needed)
    await service.handle_telegram_update(
        {
            "update_id": 21,
            "message": {
                "message_id": 901,
                "from": {"id": 42, "is_bot": False},
                "chat": {"id": int(group_id)},
                "message_thread_id": topic_a,
                "text": "Hello Visitor A!",
            },
        }
    )

    # Reply goes ONLY to Visitor A, never to Visitor B
    session_a = service.get_session(res_a1.session_id)
    session_b = service.get_session(res_b.session_id)
    assert session_a is not None and session_b is not None
    assert any(m.sender == "owner" and m.body == "Hello Visitor A!" for m in session_a.messages)
    assert not any(m.sender == "owner" for m in session_b.messages)

    # Timeout escalation for unanswered Visitor B posts into Topic B
    current_time[0] = now + timedelta(minutes=11)
    assert await service.escalate_timed_out_sessions() == 1
    assert len(emails) == 1
    assert telegram.sent[-1]["message_thread_id"] == topic_b

    # /close inside Topic A closes that topic cleanly
    await service.handle_telegram_update(
        {
            "update_id": 22,
            "message": {
                "message_id": 902,
                "from": {"id": 42, "is_bot": False},
                "chat": {"id": int(group_id)},
                "message_thread_id": topic_a,
                "text": "/close",
            },
        }
    )
    assert len(telegram.topics_closed) == 1
    assert telegram.topics_closed[0]["message_thread_id"] == topic_a


@pytest.mark.asyncio
async def test_late_visitor_email_after_timeout_sends_followup_email_and_telegram_note():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    group_id = "-1001234567890"
    service, _, telegram, emails, current_time = _make_service(
        now, telegram_owner_chat_id=group_id
    )

    # Visitor sends a message without providing an email address
    res = await service.send_visitor_message(
        ChatSendMessageRequest(body="Question without email", locale="de", page_path="/de/")
    )
    topic_id = telegram.topics_created[0]["message_thread_id"]

    # 10 minutes pass -> initial timeout email goes out with reply_to=None
    current_time[0] = now + timedelta(minutes=11)
    assert await service.escalate_timed_out_sessions() == 1
    assert len(emails) == 1
    assert emails[0]["reply_to"] is None

    # Now the visitor reads the notice and adds their email address afterwards
    current_time[0] = now + timedelta(minutes=12)
    updated = await service.update_visitor_email(res.session_id, "late@example.org")
    assert updated is not None
    assert updated.visitor_email == "late@example.org"

    # Follow-up email is sent immediately with Reply-To and original message context
    assert len(emails) == 2
    assert emails[1]["reply_to"] == "late@example.org"
    assert emails[1]["subject"].startswith(f"Re: [RadiationAtlas Chat #{res.short_code}]")
    assert "Question without email" in emails[1]["body"]

    # Telegram topic also receives a silent note with the visitor's email
    assert any(
        m["message_thread_id"] == topic_id and "late@example.org" in m["text"]
        for m in telegram.sent
    )

    # Chat displays confirmation notice to the visitor
    assert any(
        m.sender == "system" and "late@example.org" in m.body
        for m in updated.messages
    )

    # Saving the same email again must NOT send a duplicate follow-up email
    await service.update_visitor_email(res.session_id, "late@example.org")
    assert len(emails) == 2


@pytest.mark.asyncio
async def test_chats_are_deleted_twelve_months_after_last_contact():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    service, store, _, _, current_time = _make_service(now)
    old = await service.send_visitor_message(ChatSendMessageRequest(body="Old", locale="en"))
    current_time[0] = now + timedelta(days=30)
    recent = await service.send_visitor_message(ChatSendMessageRequest(body="New", locale="en"))

    assert service.delete_expired_sessions(now + timedelta(days=364)) == 0
    assert service.delete_expired_sessions(now + timedelta(days=366)) == 1
    assert store.get_session(old.session_id) is None
    assert store.list_messages(old.session_id) == []
    assert store.get_session(recent.session_id) is not None
