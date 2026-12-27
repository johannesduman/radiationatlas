"""
Background worker for the creator chat bridge:
1. Periodically escalates unanswered chats past the reply timeout via email.
2. Long-polls Telegram getUpdates (when configured) to ingest owner replies
   and /away, /online, /status commands without requiring a public webhook.
3. Deletes chats once a day after the retention period (12 months).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from app.chat.service import ChatService

logger = logging.getLogger(__name__)

ESCALATION_TICK_SEC = 30
RETENTION_TICK_SEC = 24 * 3600
TELEGRAM_POLL_TIMEOUT_SEC = 25
TELEGRAM_ERROR_BACKOFF_SEC = 5


class ChatWorker:
    """Manages async background tasks for timeout escalation and Telegram polling."""

    def __init__(self, service: ChatService) -> None:
        self._service = service
        self._escalation_task: Optional[asyncio.Task] = None
        self._telegram_task: Optional[asyncio.Task] = None
        self._retention_task: Optional[asyncio.Task] = None

    def start(self) -> None:
        """Start background tasks inside the active asyncio event loop."""
        if self._escalation_task is None:
            self._escalation_task = asyncio.create_task(self._escalation_loop())
        if self._retention_task is None:
            self._retention_task = asyncio.create_task(self._retention_loop())
        if self._service.is_telegram_configured() and self._telegram_task is None:
            self._telegram_task = asyncio.create_task(self._telegram_poll_loop())
            logger.info("Creator chat Telegram polling worker started.")
        else:
            logger.info(
                "Creator chat running without Telegram polling "
                "(set RADAR_TELEGRAM_BOT_TOKEN and RADAR_TELEGRAM_OWNER_CHAT_ID to enable)."
            )

    async def stop(self) -> None:
        """Cancel and await running background tasks on shutdown."""
        for task in (self._escalation_task, self._telegram_task, self._retention_task):
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._escalation_task = None
        self._telegram_task = None
        self._retention_task = None

    async def _escalation_loop(self) -> None:
        logger.info(
            "Creator chat escalation loop started (tick every %ds).",
            ESCALATION_TICK_SEC,
        )
        while True:
            try:
                await asyncio.sleep(ESCALATION_TICK_SEC)
                count = await self._service.escalate_timed_out_sessions()
                if count:
                    logger.info("Escalated %d unanswered chat session(s) via email.", count)
            except asyncio.CancelledError:
                logger.info("Creator chat escalation loop stopped.")
                break
            except Exception:  # noqa: BLE001
                logger.exception("Error in chat escalation loop (will retry).")

    async def _retention_loop(self) -> None:
        while True:
            try:
                count = await asyncio.to_thread(self._service.delete_expired_sessions)
                if count:
                    logger.info("Deleted %d chat session(s) after retention period.", count)
            except Exception:  # noqa: BLE001
                logger.exception("Error deleting expired chats (will retry).")
            await asyncio.sleep(RETENTION_TICK_SEC)

    async def _telegram_poll_loop(self) -> None:
        telegram = self._service.telegram
        if telegram is None:
            return

        offset_raw = self._service.store.get_state("telegram_update_offset")
        offset: Optional[int] = int(offset_raw) if offset_raw and offset_raw.isdigit() else None

        while True:
            try:
                updates = await telegram.get_updates(
                    offset=offset, timeout_sec=TELEGRAM_POLL_TIMEOUT_SEC
                )
                for update in updates:
                    update_id = update.get("update_id")
                    if isinstance(update_id, int):
                        offset = update_id + 1
                    try:
                        await self._service.handle_telegram_update(update)
                    except Exception:  # noqa: BLE001
                        logger.exception("Failed handling Telegram update %r", update_id)
                if updates and offset is not None:
                    self._service.store.set_state(
                        "telegram_update_offset",
                        str(offset),
                        datetime.now(timezone.utc),
                    )
                if not updates:
                    # Brief yield to avoid busy loop if Telegram returned early on error.
                    await asyncio.sleep(1)
            except asyncio.CancelledError:
                logger.info("Creator chat Telegram polling loop stopped.")
                break
            except Exception:  # noqa: BLE001
                logger.exception("Error in Telegram polling loop (backing off).")
                await asyncio.sleep(TELEGRAM_ERROR_BACKOFF_SEC)
