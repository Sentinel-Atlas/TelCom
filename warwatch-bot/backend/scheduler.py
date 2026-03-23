from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import ai_engine, scraper
from .bot import bot_runner
from .database import (
    get_messages_since,
    get_messages_since_for_channel,
    get_settings,
    list_channels,
    save_summary,
    update_channel_last_scanned,
)

logger = logging.getLogger(__name__)


scheduler = AsyncIOScheduler(timezone="UTC")


def _parse_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc) - timedelta(minutes=5)
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.now(timezone.utc) - timedelta(minutes=5)


async def auto_notify_job() -> None:
    cfg = get_settings()
    if not cfg.get("auto_notify"):
        return
    user_id = cfg.get("telegram_user_id")
    if not user_id:
        return

    channels = list_channels(active_only=True)
    for channel in channels:
        username = channel["username"]
        since = _parse_dt(channel.get("last_scanned"))
        await scraper.fetch_channel_messages(username, hours=6)
        new_messages = get_messages_since_for_channel(username, since)
        if not new_messages:
            update_channel_last_scanned(username, datetime.now(timezone.utc))
            continue

        for message in new_messages:
            short = await ai_engine.analyze_new_message(message)
            text = (
                f"📡 New Post — {username}\n"
                f"🕐 {message.get('timestamp')}\n\n"
                f"🧠 {short}"
            )
            await bot_runner.send_message(user_id, text)

        update_channel_last_scanned(username, datetime.now(timezone.utc))


async def scheduled_summary_job() -> None:
    cfg = get_settings()
    if not cfg.get("auto_notify"):
        return
    user_id = cfg.get("telegram_user_id")
    if not user_id:
        return

    await scraper.scan_all_channels(hours=24)
    messages = get_messages_since(24)
    if not messages:
        return

    summary_text = await ai_engine.summarize_messages(messages, 24)
    channels_scope = [c["username"] for c in list_channels(active_only=True)]
    save_summary(
        {
            "time_range_hours": 24,
            "channels_scope": channels_scope,
            "summary_text": summary_text,
            "trigger": "scheduled",
        }
    )
    await bot_runner.send_message(user_id, f"🕕 Scheduled 24h summary\n\n{summary_text}")


def start_scheduler() -> None:
    if scheduler.running:
        return

    scheduler.add_job(auto_notify_job, "interval", minutes=5, id="auto_notify_job", replace_existing=True)
    scheduler.add_job(
        scheduled_summary_job,
        "interval",
        hours=6,
        id="scheduled_summary_job",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
