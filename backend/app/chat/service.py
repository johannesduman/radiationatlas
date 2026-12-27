"""
Core domain logic for the creator chat bridge:
- Availability calculation (quiet hours in configured timezone, manual /away, live mode)
- Visitor message persistence, rate limiting, and Telegram forwarding
- Immediate email fallback during quiet hours / away / Telegram outages
- Delayed email escalation after reply timeout (default 10 minutes)
- Inbound Telegram update handling (owner replies and /away, /online, /status, /help)
"""

from __future__ import annotations

import logging
import re
import smtplib
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.chat.store import ChatStore, MessageRecord, SessionRecord
from app.chat.telegram import TelegramTransport
from app.config import Settings, settings as default_settings
from app.schemas.chat import (
    AvailabilityMode,
    ChatMessageRead,
    ChatSendMessageRequest,
    ChatSendMessageResponse,
    ChatSessionRead,
    ChatStatusResponse,
)

logger = logging.getLogger(__name__)

_SHORT_CODE_RE = re.compile(r"^#([a-zA-Z0-9]{4,16})\s+(.+)$", re.DOTALL)

# Rate limit: max messages per sliding window per client key.
RATE_LIMIT_MAX_MESSAGES = 10
RATE_LIMIT_WINDOW_SEC = 60.0

# Retention promised in the privacy policy: 12 months after the last contact.
RETENTION = timedelta(days=365)


class ChatRateLimitError(Exception):
    """Raised when a visitor exceeds the message rate limit."""


EmailSenderFn = Callable[[str, str, str, Optional[str]], bool]


def _default_utc_now() -> datetime:
    return datetime.now(timezone.utc)


def resolve_fallback_recipient(cfg: Settings) -> str:
    """Resolve the owner email address for chat fallback notifications."""
    if cfg.chat_fallback_email.strip():
        return cfg.chat_fallback_email.strip()
    recipients = [a.strip() for a in cfg.alert_recipients.split(",") if a.strip()]
    return recipients[0] if recipients else ""


def is_smtp_configured(cfg: Settings) -> bool:
    """Return True if SMTP credentials and a fallback recipient are available."""
    return bool(
        cfg.smtp_host
        and cfg.smtp_user
        and cfg.smtp_password
        and resolve_fallback_recipient(cfg)
    )


def send_fallback_email(
    subject: str,
    body: str,
    recipient: str,
    reply_to: Optional[str] = None,
    cfg: Optional[Settings] = None,
) -> bool:
    """Send a UTF-8 plaintext fallback email over implicit TLS SMTP.

    Only delivers to the owner's configured fallback recipient (never to
    arbitrary visitor addresses). Returns False instead of raising on SMTP
    errors or disabled SMTP config.
    """
    active_cfg = cfg or default_settings
    allowed_recipient = resolve_fallback_recipient(active_cfg)
    if not allowed_recipient or recipient != allowed_recipient:
        logger.warning("Refusing chat email to unconfigured recipient %r", recipient)
        return False

    if not (active_cfg.smtp_host and active_cfg.smtp_user and active_cfg.smtp_password):
        logger.info("Chat fallback email skipped (SMTP not configured): %s", subject)
        return False

    msg = EmailMessage()
    msg["From"] = active_cfg.smtp_user
    msg["To"] = recipient
    msg["Subject"] = subject.replace("\r", " ").replace("\n", " ")
    msg["Date"] = formatdate(localtime=False, usegmt=True)
    if reply_to:
        safe_reply_to = reply_to.replace("\r", "").replace("\n", "").strip()
        if "@" in safe_reply_to:
            msg["Reply-To"] = safe_reply_to
    msg.set_content(body, charset="utf-8")

    try:
        with smtplib.SMTP_SSL(
            active_cfg.smtp_host, active_cfg.smtp_port, timeout=30
        ) as server:
            server.login(active_cfg.smtp_user, active_cfg.smtp_password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("Chat fallback email failed: %s", exc)
        return False

    logger.info("Chat fallback email sent to %s: %s", recipient, subject)
    return True


def is_quiet_hours(now_utc: datetime, cfg: Settings) -> bool:
    """Check whether now_utc falls inside the configured local quiet hours."""
    start = cfg.chat_quiet_start_hour % 24
    end = cfg.chat_quiet_end_hour % 24
    if start == end:
        return False
    try:
        tz = ZoneInfo(cfg.chat_timezone)
    except ZoneInfoNotFoundError:
        logger.warning("Invalid chat timezone %r; falling back to UTC", cfg.chat_timezone)
        tz = timezone.utc
    local_hour = now_utc.astimezone(tz).hour
    if start > end:
        return local_hour >= start or local_hour < end
    return start <= local_hour < end


def _to_message_read(record: MessageRecord) -> ChatMessageRead:
    return ChatMessageRead(
        id=record.id,
        sender=record.sender,  # type: ignore[arg-type]
        body=record.body,
        created_at=record.created_at,
    )


def _format_system_notice(
    reason: str,
    locale: str,
    cfg: Settings,
    away_reason: Optional[str] = None,
    emailed: bool = True,
) -> str:
    """Build a friendly localized notice explaining email fallback to the visitor."""
    start_str = f"{cfg.chat_quiet_start_hour % 24:02d}:00"
    end_str = f"{cfg.chat_quiet_end_hour % 24:02d}:00"
    timeout_min = max(1, round(cfg.chat_reply_timeout_sec / 60))

    if locale == "de":
        email_tail = (
            "Deine Nachricht wurde direkt per E-Mail weitergeleitet. "
            if emailed
            else "Deine Nachricht wurde gespeichert. "
        )
        reply_hint = (
            "Hinterlasse oben gern deine E-Mail-Adresse für eine Antwort per Mail "
            "oder schau später wieder vorbei — dieser Chat bleibt in deinem Browser gespeichert."
        )
        if reason == "quiet_hours":
            return (
                f"Gerade ist Nachtruhe ({start_str}–{end_str} Uhr, {cfg.chat_timezone}). "
                f"{email_tail}{reply_hint}"
            )
        if reason == "away":
            extra = f" ({away_reason})" if away_reason else ""
            return f"Ich bin gerade nicht erreichbar{extra}. {email_tail}{reply_hint}"
        if reason == "timeout":
            return (
                f"Ich konnte innerhalb von {timeout_min} Minuten leider nicht live antworten. "
                f"{email_tail}{reply_hint}"
            )
        return (
            f"Der Live-Chat ist gerade offline. {email_tail}{reply_hint}"
        )

    # English default
    email_tail = (
        "Your message was forwarded directly via email. "
        if emailed
        else "Your message has been saved. "
    )
    reply_hint = (
        "Feel free to leave your email address above for an email reply, "
        "or check back later — this chat stays saved in your browser."
    )
    if reason == "quiet_hours":
        return (
            f"It is currently quiet hours ({start_str}–{end_str}, {cfg.chat_timezone}). "
            f"{email_tail}{reply_hint}"
        )
    if reason == "away":
        extra = f" ({away_reason})" if away_reason else ""
        return f"I am currently unavailable{extra}. {email_tail}{reply_hint}"
    if reason == "timeout":
        return (
            f"I could not reply live within {timeout_min} minutes. "
            f"{email_tail}{reply_hint}"
        )
    return f"Live chat is currently offline. {email_tail}{reply_hint}"


class ChatService:
    """Coordinates visitor chat sessions, Telegram sync, and email fallback."""

    def __init__(
        self,
        store: ChatStore,
        telegram: Optional[TelegramTransport] = None,
        email_sender: Optional[EmailSenderFn] = None,
        cfg: Optional[Settings] = None,
        clock: Callable[[], datetime] = _default_utc_now,
    ) -> None:
        self._store = store
        self._telegram = telegram
        self._cfg = cfg or default_settings
        self._clock = clock
        self._email_sender = email_sender or (
            lambda subject, body, recipient, reply_to: send_fallback_email(
                subject, body, recipient, reply_to=reply_to, cfg=self._cfg
            )
        )
        self._rate_lock = threading.Lock()
        self._rate_buckets: dict[str, deque[float]] = {}

    @property
    def store(self) -> ChatStore:
        return self._store

    @property
    def telegram(self) -> Optional[TelegramTransport]:
        return self._telegram

    def is_telegram_configured(self) -> bool:
        return bool(
            self._telegram is not None
            and self._cfg.telegram_bot_token.strip()
            and self._cfg.telegram_owner_chat_id.strip()
        )

    def _check_rate_limit(self, client_key: str) -> None:
        now_mono = time.monotonic()
        cutoff = now_mono - RATE_LIMIT_WINDOW_SEC
        with self._rate_lock:
            bucket = self._rate_buckets.setdefault(client_key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= RATE_LIMIT_MAX_MESSAGES:
                raise ChatRateLimitError("Too many chat messages; please wait a moment.")
            bucket.append(now_mono)

    def get_status(self, now: Optional[datetime] = None) -> ChatStatusResponse:
        now_utc = now or self._clock()
        away_flag = self._store.get_state("owner_away") == "true"
        away_reason = (self._store.get_state("owner_away_reason") or "").strip() or None
        tg_ready = self.is_telegram_configured()
        email_ready = is_smtp_configured(self._cfg)

        mode: AvailabilityMode
        if not tg_ready:
            mode = "email_only"
        elif away_flag:
            mode = "away"
        elif is_quiet_hours(now_utc, self._cfg):
            mode = "quiet_hours"
        else:
            mode = "online"

        return ChatStatusResponse(
            mode=mode,
            available_live=(mode == "online"),
            email_fallback_configured=email_ready,
            quiet_start_hour=self._cfg.chat_quiet_start_hour % 24,
            quiet_end_hour=self._cfg.chat_quiet_end_hour % 24,
            timezone=self._cfg.chat_timezone,
            reply_timeout_minutes=max(1, round(self._cfg.chat_reply_timeout_sec / 60)),
            away_reason=away_reason if mode == "away" else None,
        )

    def get_session(
        self, session_id: str, after_id: Optional[int] = None
    ) -> Optional[ChatSessionRead]:
        session = self._store.get_session(session_id)
        if session is None:
            return None
        messages = self._store.list_messages(session_id, after_id=after_id)
        return ChatSessionRead(
            session_id=session.id,
            short_code=session.short_code,
            visitor_email=session.visitor_email,
            status=self.get_status(),
            messages=[_to_message_read(m) for m in messages],
        )

    async def update_visitor_email(
        self,
        session_id: str,
        visitor_email: Optional[str],
        client_key: str = "anonymous",
    ) -> Optional[ChatSessionRead]:
        now_utc = self._clock()
        existing = self._store.get_session(session_id)
        if existing is None:
            return None

        email_changed = bool(visitor_email and visitor_email != existing.visitor_email)
        if email_changed:
            self._check_rate_limit(client_key)

        session = self._store.update_session_email(session_id, visitor_email, now_utc)
        if session is None:
            return None

        if email_changed and visitor_email:
            if self.is_telegram_configured() and self._telegram is not None:
                topic_id = session.telegram_topic_id
                tg_note = (
                    f"Contact email added: {visitor_email}"
                    if topic_id is not None
                    else f"Contact email added for [#{session.short_code}]: {visitor_email}"
                )
                await self._telegram.send_message(
                    chat_id=self._cfg.telegram_owner_chat_id,
                    text=tg_note,
                    disable_notification=True,
                    message_thread_id=topic_id,
                )

            if session.email_escalated_at is not None:
                all_messages = self._store.list_messages(session.id)
                if session.last_owner_reply_at is not None:
                    recent_messages = [
                        m
                        for m in all_messages
                        if m.created_at >= session.last_owner_reply_at
                        and m.sender == "visitor"
                    ]
                else:
                    recent_messages = [m for m in all_messages if m.sender == "visitor"]
                if not recent_messages:
                    recent_messages = all_messages[-5:]

                emailed = self._send_session_email(
                    session, recent_messages, trigger="email_added"
                )
                if emailed:
                    confirm_text = (
                        f"Danke! Deine E-Mail-Adresse ({visitor_email}) wurde zu deiner Anfrage nachgereicht."
                        if session.locale == "de"
                        else f"Thanks! Your email address ({visitor_email}) has been forwarded with your enquiry."
                    )
                    self._store.add_message(
                        session_id=session.id,
                        sender="system",
                        body=confirm_text,
                        now=now_utc,
                    )

        messages = self._store.list_messages(session_id)
        return ChatSessionRead(
            session_id=session.id,
            short_code=session.short_code,
            visitor_email=session.visitor_email,
            status=self.get_status(now_utc),
            messages=[_to_message_read(m) for m in messages],
        )

    def _uses_forum_topics(self) -> bool:
        """Group/supergroup chat IDs are negative; create one Topic per visitor inquiry."""
        return self._cfg.telegram_owner_chat_id.strip().startswith("-")

    async def _ensure_session_topic(self, session: SessionRecord) -> Optional[int]:
        """Create and persist a dedicated Telegram Forum Topic for this session if configured."""
        if session.telegram_topic_id is not None:
            return session.telegram_topic_id
        if not self._uses_forum_topics() or self._telegram is None:
            return None

        page_suffix = f" · {session.page_path}" if session.page_path else ""
        topic_name = f"#{session.short_code}{page_suffix}"[:120]
        topic_id = await self._telegram.create_forum_topic(
            chat_id=self._cfg.telegram_owner_chat_id,
            name=topic_name,
        )
        if topic_id is not None:
            self._store.set_session_telegram_topic_id(session.id, topic_id)
            session.telegram_topic_id = topic_id
        return topic_id

    def _format_telegram_visitor_message(
        self,
        session: SessionRecord,
        body: str,
        emailed: bool,
        in_topic: bool = False,
    ) -> str:
        header_tag = f"#{session.short_code}"
        if in_topic:
            meta: list[str] = []
            if session.visitor_email:
                meta.append(f"Email: {session.visitor_email}")
            if emailed:
                meta.append("Forwarded via email (quiet hours/away)")
            if meta:
                return f"{body}\n\n— " + " · ".join(meta)
            return body

        lines = [f"💬 RadiationAtlas Chat [{header_tag}]"]
        if session.page_path:
            lines.append(f"Page: {session.page_path}")
        if session.visitor_email:
            lines.append(f"Email: {session.visitor_email}")
        if emailed:
            lines.append("Status: forwarded via email (quiet hours/away)")
        lines.append("")
        lines.append(body)
        lines.append("")
        lines.append(f"Reply directly to this message (or send {header_tag} <reply>).")
        return "\n".join(lines)

    def _send_session_email(
        self,
        session: SessionRecord,
        messages: list[MessageRecord],
        trigger: str,
    ) -> bool:
        recipient = resolve_fallback_recipient(self._cfg)
        if not recipient:
            logger.info("Chat email fallback skipped (no fallback recipient configured).")
            return False

        trigger_label = {
            "quiet_hours": "Quiet hours",
            "away": "Creator away",
            "timeout": "Unanswered timeout",
            "email_only": "Live chat offline",
            "telegram_error": "Telegram delivery failed",
            "email_added": "Contact email added",
        }.get(trigger, trigger)

        subject_prefix = "Re: " if trigger == "email_added" else ""
        subject = f"{subject_prefix}[RadiationAtlas Chat #{session.short_code}] {trigger_label}"
        lines = [
            f"Session: #{session.short_code} ({session.id})",
            f"Reason: {trigger_label}",
            f"Language: {session.locale}",
            f"Page: {session.page_path or '-'}",
            f"Visitor email: {session.visitor_email or '(not provided)'}",
            "",
            "Messages:",
        ]
        for msg in messages:
            ts = msg.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
            lines.append(f"[{ts}] {msg.sender}: {msg.body}")
        lines.append("")
        lines.append(
            "You can reply via email (if visitor email was provided) or via Telegram "
            f"using '#{session.short_code} <your reply>'."
        )
        return self._email_sender(
            subject,
            "\n".join(lines),
            recipient,
            session.visitor_email,
        )

    async def send_visitor_message(
        self,
        req: ChatSendMessageRequest,
        client_key: str = "anonymous",
    ) -> ChatSendMessageResponse:
        self._check_rate_limit(client_key)
        now_utc = self._clock()

        session = self._store.get_or_create_session(
            session_id=req.session_id,
            locale=req.locale,
            page_path=req.page_path,
            visitor_email=req.visitor_email,
            now=now_utc,
        )
        visitor_msg = self._store.add_message(
            session_id=session.id,
            sender="visitor",
            body=req.body,
            now=now_utc,
        )
        session = self._store.mark_visitor_message(session.id, now_utc)
        status = self.get_status(now_utc)

        emailed_immediately = False
        system_notice: Optional[MessageRecord] = None

        if status.available_live and self._telegram is not None:
            topic_id = await self._ensure_session_topic(session)
            tg_text = self._format_telegram_visitor_message(
                session, req.body, emailed=False, in_topic=(topic_id is not None)
            )
            tg_msg_id = await self._telegram.send_message(
                chat_id=self._cfg.telegram_owner_chat_id,
                text=tg_text,
                disable_notification=False,
                message_thread_id=topic_id,
            )
            if tg_msg_id is not None:
                self._store.set_message_telegram_id(visitor_msg.id, tg_msg_id)
            else:
                # Telegram delivery failed: fall back to email immediately.
                emailed_immediately = self._send_session_email(
                    session, [visitor_msg], trigger="telegram_error"
                )
                self._store.mark_email_escalated(session.id, now_utc)
                notice_text = _format_system_notice(
                    "telegram_error",
                    session.locale,
                    self._cfg,
                    emailed=emailed_immediately,
                )
                system_notice = self._store.add_message(
                    session_id=session.id,
                    sender="system",
                    body=notice_text,
                    now=now_utc,
                )
        else:
            # Quiet hours, manual away, or email-only mode: send email right away.
            emailed_immediately = self._send_session_email(
                session, [visitor_msg], trigger=status.mode
            )
            self._store.mark_email_escalated(session.id, now_utc)

            # Still copy silently to Telegram if configured so the owner can reply later.
            if self.is_telegram_configured() and self._telegram is not None:
                topic_id = await self._ensure_session_topic(session)
                tg_text = self._format_telegram_visitor_message(
                    session,
                    req.body,
                    emailed=emailed_immediately,
                    in_topic=(topic_id is not None),
                )
                tg_msg_id = await self._telegram.send_message(
                    chat_id=self._cfg.telegram_owner_chat_id,
                    text=tg_text,
                    disable_notification=True,
                    message_thread_id=topic_id,
                )
                if tg_msg_id is not None:
                    self._store.set_message_telegram_id(visitor_msg.id, tg_msg_id)

            notice_text = _format_system_notice(
                status.mode,
                session.locale,
                self._cfg,
                away_reason=status.away_reason,
                emailed=emailed_immediately,
            )
            system_notice = self._store.add_message(
                session_id=session.id,
                sender="system",
                body=notice_text,
                now=now_utc,
            )

        return ChatSendMessageResponse(
            session_id=session.id,
            short_code=session.short_code,
            visitor_email=session.visitor_email,
            status=status,
            message=_to_message_read(visitor_msg),
            system_notice=_to_message_read(system_notice) if system_notice else None,
            emailed_immediately=emailed_immediately,
        )

    async def escalate_timed_out_sessions(
        self, now: Optional[datetime] = None
    ) -> int:
        """Escalate unanswered sessions past reply_timeout_sec via email."""
        now_utc = now or self._clock()
        cutoff = now_utc - timedelta(seconds=self._cfg.chat_reply_timeout_sec)
        due_sessions = self._store.list_due_escalations(cutoff)
        escalated_count = 0

        for session in due_sessions:
            all_messages = self._store.list_messages(session.id)
            if session.last_owner_reply_at is not None:
                recent_messages = [
                    m
                    for m in all_messages
                    if m.created_at >= session.last_owner_reply_at
                    and m.sender == "visitor"
                ]
            else:
                recent_messages = [m for m in all_messages if m.sender == "visitor"]
            if not recent_messages:
                recent_messages = all_messages[-5:]

            emailed = self._send_session_email(
                session, recent_messages, trigger="timeout"
            )
            self._store.mark_email_escalated(session.id, now_utc)
            notice_text = _format_system_notice(
                "timeout",
                session.locale,
                self._cfg,
                emailed=emailed,
            )
            self._store.add_message(
                session_id=session.id,
                sender="system",
                body=notice_text,
                now=now_utc,
            )

            if self.is_telegram_configured() and self._telegram is not None:
                timeout_min = max(1, round(self._cfg.chat_reply_timeout_sec / 60))
                await self._telegram.send_message(
                    chat_id=self._cfg.telegram_owner_chat_id,
                    text=(
                        f"⏰ Chat [#{session.short_code}] was escalated via email "
                        f"after {timeout_min} min without a reply."
                    ),
                    disable_notification=True,
                    message_thread_id=session.telegram_topic_id,
                )
            escalated_count += 1

        return escalated_count

    def delete_expired_sessions(self, now: Optional[datetime] = None) -> int:
        """Delete chats whose last contact is longer ago than RETENTION."""
        return self._store.delete_sessions_before((now or self._clock()) - RETENTION)

    async def handle_telegram_update(
        self, update: dict[str, Any], now: Optional[datetime] = None
    ) -> bool:
        """Process a single Telegram Bot API update from the owner chat.

        Returns True if the update was handled, False if ignored.
        """
        message = update.get("message")
        if not isinstance(message, dict):
            return False

        chat = message.get("chat") or {}
        chat_id = str(chat.get("id", ""))
        owner_chat_id = self._cfg.telegram_owner_chat_id.strip()
        if not owner_chat_id or chat_id != owner_chat_id:
            return False

        # Ignore messages sent by bots (including this bot itself)
        sender_user = message.get("from")
        if isinstance(sender_user, dict) and sender_user.get("is_bot") is True:
            return False

        text = (message.get("text") or "").strip()
        if not text:
            return False

        now_utc = now or self._clock()
        msg_id = message.get("message_id")
        tg_msg_id = int(msg_id) if isinstance(msg_id, int) else None
        raw_thread_id = message.get("message_thread_id")
        thread_id = int(raw_thread_id) if isinstance(raw_thread_id, int) else None

        # Owner commands (strip optional @botname suffix used in groups)
        first_token = text.split(None, 1)[0].lower()
        cmd = first_token.split("@", 1)[0]
        cmd_arg = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else ""

        if cmd == "/away":
            reason = cmd_arg
            self._store.set_state("owner_away", "true", now_utc)
            self._store.set_state("owner_away_reason", reason, now_utc)
            reply = (
                f"🌙 Away mode enabled ({reason}). Incoming messages will go straight to email."
                if reason
                else "🌙 Away mode enabled. Incoming messages will go straight to email."
            )
            if self._telegram is not None:
                await self._telegram.send_message(
                    owner_chat_id, reply, message_thread_id=thread_id
                )
            return True

        if cmd == "/online":
            self._store.set_state("owner_away", "false", now_utc)
            self._store.set_state("owner_away_reason", "", now_utc)
            if self._telegram is not None:
                await self._telegram.send_message(
                    owner_chat_id,
                    "✅ Back online. Live Telegram replies are active outside quiet hours.",
                    message_thread_id=thread_id,
                )
            return True

        if cmd == "/status":
            st = self.get_status(now_utc)
            unanswered = self._store.count_unanswered_sessions()
            summary = (
                f"Status: {st.mode}\n"
                f"Live available: {'yes' if st.available_live else 'no'}\n"
                f"Quiet hours: {st.quiet_start_hour:02d}:00–{st.quiet_end_hour:02d}:00 ({st.timezone})\n"
                f"Email fallback ready: {'yes' if st.email_fallback_configured else 'no'}\n"
                f"Unanswered chats: {unanswered}"
            )
            if st.away_reason:
                summary += f"\nAway reason: {st.away_reason}"
            if self._telegram is not None:
                await self._telegram.send_message(
                    owner_chat_id, summary, message_thread_id=thread_id
                )
            return True

        if cmd == "/close":
            if thread_id is not None and self._telegram is not None:
                topic_session = self._store.find_session_by_telegram_topic_id(thread_id)
                await self._telegram.close_forum_topic(owner_chat_id, thread_id)
                label = f"[#{topic_session.short_code}]" if topic_session else ""
                await self._telegram.send_message(
                    owner_chat_id,
                    f"🔒 Closed topic {label}.".strip(),
                    disable_notification=True,
                    message_thread_id=thread_id,
                )
            return True

        if cmd in ("/help", "/start"):
            help_text = (
                "RadiationAtlas Creator Chat commands:\n"
                "• In a Forum Topic group: simply write inside a visitor's topic to reply\n"
                "• Or reply directly to any visitor message / send #<code_id> <reply>\n"
                "• /close — archive the current visitor topic\n"
                "• /away [reason] — route new chats straight to email\n"
                "• /online — re-enable live chat\n"
                "• /status — show availability and open chats"
            )
            if self._telegram is not None:
                await self._telegram.send_message(
                    owner_chat_id, help_text, message_thread_id=thread_id
                )
            return True

        # Route owner reply to the matching visitor session
        target_session: Optional[SessionRecord] = None
        routed_via_topic = False
        reply_body = text

        if thread_id is not None:
            target_session = self._store.find_session_by_telegram_topic_id(thread_id)
            if target_session is not None:
                routed_via_topic = True

        if target_session is None:
            reply_to = message.get("reply_to_message")
            if isinstance(reply_to, dict) and isinstance(reply_to.get("message_id"), int):
                target_session = self._store.find_session_by_telegram_message_id(
                    int(reply_to["message_id"])
                )

        if target_session is None:
            match = _SHORT_CODE_RE.match(text)
            if match:
                code, extracted = match.group(1), match.group(2).strip()
                target_session = self._store.find_session_by_short_code(code)
                reply_body = extracted

        if target_session is None:
            if self._telegram is not None:
                await self._telegram.send_message(
                    owner_chat_id,
                    "Please write inside a visitor's topic, reply directly to a visitor message, or prefix with #<code> <message>.",
                    message_thread_id=thread_id,
                )
            return True

        if not reply_body:
            return True

        self._store.add_message(
            session_id=target_session.id,
            sender="owner",
            body=reply_body,
            now=now_utc,
            telegram_message_id=tg_msg_id,
        )
        self._store.mark_owner_reply(target_session.id, now_utc)
        if self._telegram is not None and not routed_via_topic:
            await self._telegram.send_message(
                owner_chat_id,
                f"✅ Delivered to [#{target_session.short_code}].",
                disable_notification=True,
            )
        return True
