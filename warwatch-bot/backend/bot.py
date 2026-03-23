from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from telegram import Update
from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes

from . import ai_engine, scraper
from .database import (
    get_messages_since,
    get_recent_summaries,
    get_settings,
    get_status_counts,
    list_channels,
    save_summary,
)
from .search import run_keyword_search

logger = logging.getLogger(__name__)


START_MESSAGE = """👋 Welcome to WarWatch Bot

Available commands:
/summary24 — Summary of last 24 hours
/summary48 — Summary of last 48 hours
/search <word> — Search for a keyword
/channels — List monitored channels
/status — Bot and AI status
/help — Show this message
"""


class WarWatchTelegramBot:
    def __init__(self) -> None:
        self.application: Application | None = None
        self._running = False

    async def _summary_command(self, update: Update, hours: int) -> None:
        if not update.message:
            return
        await update.message.reply_text("⏳ Scanning channels and generating summary...")

        await scraper.scan_all_channels(hours=hours)
        messages = get_messages_since(hours)
        if not messages:
            await update.message.reply_text(f"⚠️ No messages found in the last {hours} hours.")
            return

        summary_text = await ai_engine.summarize_messages(messages, hours)
        channels_scope = [c["username"] for c in list_channels(active_only=True)]
        save_summary(
            {
                "time_range_hours": hours,
                "channels_scope": channels_scope,
                "summary_text": summary_text,
                "trigger": "manual",
            }
        )

        await update.message.reply_text(summary_text[:4000])

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text(START_MESSAGE)

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text(START_MESSAGE)

    async def cmd_summary24(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._summary_command(update, 24)

    async def cmd_summary48(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._summary_command(update, 48)

    async def cmd_search(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return
        if not context.args:
            await update.message.reply_text("Usage: /search <keyword>")
            return

        keyword = " ".join(context.args).strip()
        await update.message.reply_text(f"🔍 Searching for: {keyword}...")
        result = await run_keyword_search(keyword)
        if result["count"] == 0:
            await update.message.reply_text(f'❌ No messages found matching "{keyword}".')
            return

        response = f"🔍 Search results for: {keyword}\n\n{result['summary']}"
        await update.message.reply_text(response[:4000])

    async def cmd_channels(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return
        channels = list_channels()
        if not channels:
            await update.message.reply_text("No channels configured.")
            return

        lines = []
        for item in channels:
            icon = "✅" if item["is_active"] else "⏸"
            added = item["date_added"][:10] if item.get("date_added") else "unknown"
            lines.append(f"{icon} {item['username']} — added {added}")
        await update.message.reply_text("\n".join(lines))

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return

        cfg = get_settings()
        counts = get_status_counts()
        provider = (cfg.get("ai_provider") or "groq").lower()
        model = cfg.get("ai_model") or "default"
        auto_notify = "on" if cfg.get("auto_notify") else "off"
        last_scan = counts.get("last_scan") or "never"

        status = (
            f"📊 Status\n"
            f"- Channels: {counts['channels_active']}/{counts['channels_total']} active\n"
            f"- AI: {provider} ({model})\n"
            f"- Last scan: {last_scan}\n"
            f"- Total messages: {counts['messages_total']}\n"
            f"- Auto-notify: {auto_notify}"
        )
        await update.message.reply_text(status)

    async def start(self) -> None:
        cfg = get_settings()
        token = cfg.get("telegram_bot_token")
        if not token:
            logger.warning("Telegram bot token is missing; bot will not start")
            return

        if self._running:
            return

        self.application = ApplicationBuilder().token(token).build()
        self.application.add_handler(CommandHandler("start", self.cmd_start))
        self.application.add_handler(CommandHandler("help", self.cmd_help))
        self.application.add_handler(CommandHandler("summary24", self.cmd_summary24))
        self.application.add_handler(CommandHandler("summary48", self.cmd_summary48))
        self.application.add_handler(CommandHandler("search", self.cmd_search))
        self.application.add_handler(CommandHandler("channels", self.cmd_channels))
        self.application.add_handler(CommandHandler("status", self.cmd_status))

        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling()
        self._running = True
        logger.info("Telegram bot started")

    async def stop(self) -> None:
        if not self.application or not self._running:
            return
        await self.application.updater.stop()
        await self.application.stop()
        await self.application.shutdown()
        self._running = False
        logger.info("Telegram bot stopped")

    async def send_message(self, user_id: str, text: str) -> None:
        if not self.application:
            return
        try:
            await self.application.bot.send_message(chat_id=user_id, text=text[:4000])
        except Exception:
            logger.exception("Failed to send telegram message")


bot_runner = WarWatchTelegramBot()
