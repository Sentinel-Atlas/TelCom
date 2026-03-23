from __future__ import annotations

from . import ai_engine
from .database import log_search, search_messages


async def run_keyword_search(keyword: str) -> dict:
    messages = search_messages(keyword)
    ai_summary = await ai_engine.summarize_search_results(messages, keyword) if messages else ""
    log_search(keyword, len(messages), ai_summary)
    return {"keyword": keyword, "count": len(messages), "summary": ai_summary, "messages": messages}
