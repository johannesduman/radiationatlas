"""
Lightweight async Telegram Bot API client using httpx.

Uses outbound long-polling (getUpdates) instead of an inbound webhook so the
bridge works behind reverse-proxy basic_auth and in local development without
exposing an extra public endpoint. Supports Telegram Forum Topics so every
visitor inquiry can live in its own dedicated chat thread.
"""

from __future__ import annotations

import logging
from typing import Any, Optional, Protocol

import httpx

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org"


class TelegramTransport(Protocol):
    """Minimal transport interface for sending messages, managing topics, and polling updates."""

    async def send_message(
        self,
        chat_id: str,
        text: str,
        disable_notification: bool = False,
        message_thread_id: Optional[int] = None,
    ) -> Optional[int]: ...

    async def create_forum_topic(
        self,
        chat_id: str,
        name: str,
    ) -> Optional[int]: ...

    async def close_forum_topic(
        self,
        chat_id: str,
        message_thread_id: int,
    ) -> bool: ...

    async def get_updates(
        self,
        offset: Optional[int] = None,
        timeout_sec: int = 25,
    ) -> list[dict[str, Any]]: ...


class TelegramClient:
    """Async HTTP client for Telegram Bot API messaging, forum topics, and getUpdates."""

    def __init__(self, bot_token: str) -> None:
        self._base_url = f"{TELEGRAM_API_BASE}/bot{bot_token}"

    async def send_message(
        self,
        chat_id: str,
        text: str,
        disable_notification: bool = False,
        message_thread_id: Optional[int] = None,
    ) -> Optional[int]:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "disable_notification": disable_notification,
        }
        # Telegram uses thread ID 1 for the General topic, where omitting the field is required.
        if message_thread_id is not None and message_thread_id != 1:
            payload["message_thread_id"] = message_thread_id
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(f"{self._base_url}/sendMessage", json=payload)
                resp.raise_for_status()
                data = resp.json()
                if not data.get("ok"):
                    logger.warning("Telegram sendMessage rejected: %s", data)
                    return None
                msg_id = data.get("result", {}).get("message_id")
                return int(msg_id) if msg_id is not None else None
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Telegram sendMessage failed: %s", exc)
            return None

    async def create_forum_topic(
        self,
        chat_id: str,
        name: str,
    ) -> Optional[int]:
        """Create a dedicated Forum Topic inside a supergroup with Topics enabled."""
        payload = {
            "chat_id": chat_id,
            "name": name[:128],
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{self._base_url}/createForumTopic", json=payload
                )
                resp.raise_for_status()
                data = resp.json()
                if not data.get("ok"):
                    logger.warning("Telegram createForumTopic rejected: %s", data)
                    return None
                thread_id = data.get("result", {}).get("message_thread_id")
                return int(thread_id) if thread_id is not None else None
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Telegram createForumTopic failed: %s", exc)
            return None

    async def close_forum_topic(
        self,
        chat_id: str,
        message_thread_id: int,
    ) -> bool:
        """Close/archive a Forum Topic once an inquiry is resolved."""
        payload = {
            "chat_id": chat_id,
            "message_thread_id": message_thread_id,
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{self._base_url}/closeForumTopic", json=payload
                )
                resp.raise_for_status()
                return bool(resp.json().get("ok"))
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Telegram closeForumTopic failed: %s", exc)
            return False

    async def get_updates(
        self,
        offset: Optional[int] = None,
        timeout_sec: int = 25,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "timeout": timeout_sec,
            "allowed_updates": ["message"],
        }
        if offset is not None:
            params["offset"] = offset
        try:
            async with httpx.AsyncClient(timeout=float(timeout_sec) + 10.0) as client:
                resp = await client.post(f"{self._base_url}/getUpdates", json=params)
                resp.raise_for_status()
                data = resp.json()
                if not data.get("ok"):
                    logger.warning("Telegram getUpdates rejected: %s", data)
                    return []
                result = data.get("result")
                return result if isinstance(result, list) else []
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Telegram getUpdates failed: %s", exc)
            return []
