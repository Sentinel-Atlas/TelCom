from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai_engine, scraper
from .bot import bot_runner
from .database import (
    add_channel,
    get_messages_since,
    get_recent_summaries,
    get_settings,
    get_status_counts,
    init_db,
    list_channels,
    remove_channel,
    save_settings,
    save_summary,
    search_messages,
    toggle_channel,
)
from .scheduler import start_scheduler, stop_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="WarWatch Bot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/assets", StaticFiles(directory=frontend_dir), name="assets")


class SettingsPayload(BaseModel):
    telegram_bot_token: str = ""
    telegram_user_id: str = ""
    ai_provider: str = "groq"
    ai_api_key: str = ""
    ai_model: str = ""
    auto_notify: bool = True
    ollama_host: str = "http://localhost:11434"


class AddChannelPayload(BaseModel):
    username: str = Field(..., min_length=2)


class ToggleChannelPayload(BaseModel):
    is_active: bool


class TriggerSummaryPayload(BaseModel):
    hours: int = 24


def _mask_api_key(data: dict[str, Any]) -> dict[str, Any]:
    clone = dict(data)
    value = clone.get("ai_api_key", "") or ""
    if value:
        clone["ai_api_key"] = f"{value[:3]}***{value[-2:]}" if len(value) > 5 else "***"
    return clone


@app.on_event("startup")
async def on_startup() -> None:
    init_db()
    _ = get_settings()
    start_scheduler()
    asyncio.create_task(bot_runner.start())
    logger.info("WarWatch app started")


@app.on_event("shutdown")
async def on_shutdown() -> None:
    stop_scheduler()
    await bot_runner.stop()


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(frontend_dir / "index.html")


@app.get("/api/settings")
async def api_get_settings() -> dict[str, Any]:
    return _mask_api_key(get_settings())


@app.post("/api/settings")
async def api_save_settings(payload: SettingsPayload) -> dict[str, Any]:
    saved = save_settings(payload.model_dump())
    return _mask_api_key(saved)


@app.get("/api/channels")
async def api_list_channels() -> list[dict[str, Any]]:
    return list_channels()


@app.post("/api/channels")
async def api_add_channel(payload: AddChannelPayload) -> dict[str, Any]:
    return add_channel(payload.username)


@app.delete("/api/channels/{username}")
async def api_delete_channel(username: str) -> dict[str, bool]:
    ok = remove_channel(username)
    if not ok:
        raise HTTPException(status_code=404, detail="Channel not found")
    return {"ok": True}


@app.patch("/api/channels/{username}")
async def api_toggle_channel(username: str, payload: ToggleChannelPayload) -> dict[str, bool]:
    ok = toggle_channel(username, payload.is_active)
    if not ok:
        raise HTTPException(status_code=404, detail="Channel not found")
    return {"ok": True}


@app.get("/api/summaries")
async def api_summaries(limit: int = Query(20, ge=1, le=100)) -> list[dict[str, Any]]:
    return get_recent_summaries(limit=limit)


@app.get("/api/messages")
async def api_messages(hours: int = Query(24, ge=1, le=168)) -> list[dict[str, Any]]:
    return get_messages_since(hours)


@app.get("/api/search")
async def api_search(q: str = Query(..., min_length=1)) -> dict[str, Any]:
    messages = search_messages(q)
    summary = await ai_engine.summarize_search_results(messages, q) if messages else ""
    return {"query": q, "count": len(messages), "summary": summary, "messages": messages}


@app.get("/api/status")
async def api_status() -> dict[str, Any]:
    cfg = get_settings()
    counts = get_status_counts()
    return {
        **counts,
        "ai_provider": cfg.get("ai_provider", "groq"),
        "ai_model": cfg.get("ai_model", ""),
        "auto_notify": bool(cfg.get("auto_notify")),
        "bot_enabled": bool(cfg.get("telegram_bot_token")),
    }


@app.post("/api/trigger-summary")
async def api_trigger_summary(payload: TriggerSummaryPayload) -> dict[str, Any]:
    hours = payload.hours if payload.hours in (24, 48) else 24
    scan_result = await scraper.scan_all_channels(hours=hours)
    messages = get_messages_since(hours)
    if not messages:
        return {"ok": True, "summary": f"⚠️ No messages found in the last {hours} hours.", "scan": scan_result}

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
    return {"ok": True, "summary": summary_text, "scan": scan_result}
