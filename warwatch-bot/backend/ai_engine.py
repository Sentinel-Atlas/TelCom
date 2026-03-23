from __future__ import annotations

import asyncio
import logging
from typing import Any

import google.generativeai as genai
import ollama
from groq import Groq

from .database import get_settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a war and conflict news analyst. You will be given raw Telegram messages from conflict news channels. Your job is to extract and summarize the most important developments.

Always respond in this exact format:

🗺️ LOCATIONS: List every city, region, or country mentioned in attacks or events
💀 CASUALTIES: Who was killed, injured, or captured — include numbers if mentioned
💥 STRIKES & ATTACKS: Missile strikes, drone attacks, airstrikes, bombings — list each one
🔫 FRONTLINE UPDATES: Troop movements, territory changes, advances or retreats
🚨 URGENT/BREAKING: Any breaking developments or urgent alerts
📰 OTHER NEWS: Ceasefires, negotiations, political developments, humanitarian news
🕐 PERIOD COVERED: State the time range and number of messages analyzed

Be factual and concise. Do not editorialize or express opinions. If information is unclear or unconfirmed, mark it with (unconfirmed)."""


def _build_input(messages: list[dict[str, Any]], hours: int | None = None) -> str:
    chunks: list[str] = []
    for msg in messages:
        text = (msg.get("text") or "").strip()
        caption = (msg.get("media_caption") or "").strip()
        channel = msg.get("channel_username", "unknown")
        timestamp = msg.get("timestamp", "")
        payload = f"[{timestamp}] {channel}\n{text}\n{caption}".strip()
        chunks.append(payload)

    merged = "\n\n".join(chunks)
    if len(merged) > 12000:
        merged = merged[:12000]

    if hours:
        return f"Analyze the following bilingual (Persian/Farsi and English) war updates from the last {hours} hours.\n\n{merged}"
    return f"Analyze the following bilingual (Persian/Farsi and English) war updates.\n\n{merged}"


def _build_provider() -> tuple[str, str, str, str]:
    cfg = get_settings()
    provider = (cfg.get("ai_provider") or "groq").lower()
    api_key = cfg.get("ai_api_key") or ""
    model = cfg.get("ai_model") or "llama3-8b-8192"
    ollama_host = cfg.get("ollama_host") or "http://localhost:11434"
    return provider, api_key, model, ollama_host


async def _summarize_with_groq(prompt: str, api_key: str, model: str) -> str:
    def _run() -> str:
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        return (response.choices[0].message.content or "").strip()

    return await asyncio.to_thread(_run)


async def _summarize_with_gemini(prompt: str, api_key: str, model: str) -> str:
    def _run() -> str:
        genai.configure(api_key=api_key)
        g_model = genai.GenerativeModel(model or "gemini-1.5-flash")
        response = g_model.generate_content(f"{SYSTEM_PROMPT}\n\n{prompt}")
        return (response.text or "").strip()

    return await asyncio.to_thread(_run)


async def _summarize_with_ollama(prompt: str, model: str, ollama_host: str) -> str:
    def _run() -> str:
        client = ollama.Client(host=ollama_host)
        response = client.chat(
            model=model or "llama3",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        return (response["message"]["content"] or "").strip()

    return await asyncio.to_thread(_run)


async def summarize_messages(messages: list[dict[str, Any]], hours: int) -> str:
    if not messages:
        return f"⚠️ No messages found in the last {hours} hours."

    provider, api_key, model, ollama_host = _build_provider()
    prompt = _build_input(messages, hours=hours)

    try:
        if provider == "groq":
            return await _summarize_with_groq(prompt, api_key, model)
        if provider == "gemini":
            return await _summarize_with_gemini(prompt, api_key, model or "gemini-1.5-flash")
        return await _summarize_with_ollama(prompt, model, ollama_host)
    except Exception:
        logger.exception("AI summarization failed")
        return "AI summarization failed. Please check provider settings and try again."


async def summarize_search_results(messages: list[dict[str, Any]], keyword: str) -> str:
    if not messages:
        return f'❌ No messages found matching "{keyword}".'

    provider, api_key, model, ollama_host = _build_provider()
    source = _build_input(messages)
    prompt = (
        f'You are a war news analyst. The following messages were found by searching for the keyword "{keyword}". '
        f'Summarize what these messages say about "{keyword}" — include locations, events, dates, and key facts mentioned.\n\n{source}'
    )

    try:
        if provider == "groq":
            return await _summarize_with_groq(prompt, api_key, model)
        if provider == "gemini":
            return await _summarize_with_gemini(prompt, api_key, model or "gemini-1.5-flash")
        return await _summarize_with_ollama(prompt, model, ollama_host)
    except Exception:
        logger.exception("AI search summary failed")
        return "AI search summarization failed."


async def analyze_new_message(message: dict[str, Any]) -> str:
    provider, api_key, model, ollama_host = _build_provider()
    text = _build_input([message])
    prompt = (
        "Summarize this single war/conflict update in 2-3 factual sentences. "
        "Preserve key details, location names, and numbers. Support Persian/Farsi and English.\n\n"
        f"{text}"
    )
    try:
        if provider == "groq":
            return await _summarize_with_groq(prompt, api_key, model)
        if provider == "gemini":
            return await _summarize_with_gemini(prompt, api_key, model or "gemini-1.5-flash")
        return await _summarize_with_ollama(prompt, model, ollama_host)
    except Exception:
        logger.exception("AI single-message analysis failed")
        return "Unable to analyze this message right now."
