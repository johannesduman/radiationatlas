"""
Lightweight async Telegram Bot API client using httpx.

Uses outbound long-polling (getUpdates) instead of an inbound webhook so the
bridge works behind reverse-proxy basic_auth and in local development without
exposing an extra public endpoint.
"""

from __future__ import annotations

import logging
from typing import Any, Optional, Protocol

import httpx

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org"


class TelegramTransport(Protocol):
    """Minimal transport interface for sending messages and polling updates."""

    async def send_message(
        self,
        chat_id: str,
        text: str,
        disable_notification: bool = False,
    ) -> Optional[int]: ...

    async def get_updates(
        self,
        offset: Optional[int] = None,
        timeout_sec: int = 25,
    ) -> list[dict[str, Any]]: ...


class TelegramClient:
    """Async HTTP client for Telegram Bot API sendMessage and getUpdates."""

    def __init__(self, bot_token: str) -> None:
        self._base_url = f"{TELEGRAM_API_BASE}/bot{bot_token}"

    async def send_message(
        self,
        chat_id: str,
        text: str,
        disable_notification: bool = False,
    ) -> Optional[int]:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "disable_notification": disable_notification,
        }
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
