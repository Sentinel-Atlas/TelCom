from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from telethon import TelegramClient
from telethon.errors import FloodWaitError, UsernameInvalidError, UsernameNotOccupiedError
from telethon.tl.types import MessageMediaDocument, MessageMediaPhoto

from .config import settings
from .database import list_channels, save_messages, update_channel_last_scanned

logger = logging.getLogger(__name__)

client = TelegramClient(
    settings.telethon_session_name,
    int(settings.telegram_api_id) if settings.telegram_api_id else 0,
    settings.telegram_api_hash,
)


def _get_media_type(message) -> tuple[bool, str, str]:
    if not message.media:
        return False, "", ""

    caption = message.message or ""
    if isinstance(message.media, MessageMediaPhoto):
        return True, "photo", caption
    if isinstance(message.media, MessageMediaDocument):
        if message.video:
            return True, "video", caption
        return True, "document", caption
    return True, "media", caption


async def fetch_channel_messages(channel_username: str, hours: int = 24) -> list[dict]:
    if not settings.telegram_api_id or not settings.telegram_api_hash:
        logger.warning("Telethon credentials are missing; cannot fetch messages")
        return []

    now = datetime.now(timezone.utc)
    limit_time = now - timedelta(hours=hours)
    collected: list[dict] = []

    try:
        if not client.is_connected():
            await client.connect()

        async for message in client.iter_messages(channel_username, reverse=False):
            if not message.date:
                continue
            ts = message.date.astimezone(timezone.utc)
            if ts < limit_time:
                break

            has_media, media_type, caption = _get_media_type(message)
            collected.append(
                {
                    "channel_username": channel_username,
                    "message_id": int(message.id),
                    "text": message.message or "",
                    "media_caption": caption or "",
                    "has_media": has_media,
                    "media_type": media_type,
                    "timestamp": ts,
                }
            )

    except FloodWaitError as exc:
        logger.warning("Flood wait for %s seconds while fetching %s", exc.seconds, channel_username)
        await asyncio.sleep(exc.seconds + 1)
    except (UsernameInvalidError, UsernameNotOccupiedError):
        logger.exception("Channel %s is invalid or not found", channel_username)
    except Exception:
        logger.exception("Unexpected error while fetching %s", channel_username)

    if collected:
        inserted = save_messages(collected)
        logger.info("Fetched %s messages from %s (%s inserted)", len(collected), channel_username, inserted)
    return collected


async def scan_all_channels(hours: int = 24) -> dict[str, int]:
    channels = list_channels(active_only=True)
    total_collected = 0
    per_channel: dict[str, int] = {}

    for channel in channels:
        username = channel["username"]
        messages = await fetch_channel_messages(username, hours=hours)
        per_channel[username] = len(messages)
        total_collected += len(messages)
        update_channel_last_scanned(username, datetime.now(timezone.utc))
        await asyncio.sleep(1)

    return {"channels_scanned": len(channels), "messages_collected": total_collected, **per_channel}
