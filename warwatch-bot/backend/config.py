from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()


@dataclass
class Settings:
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_user_id: str = os.getenv("TELEGRAM_USER_ID", "")
    telegram_api_id: str = os.getenv("TELEGRAM_API_ID", "")
    telegram_api_hash: str = os.getenv("TELEGRAM_API_HASH", "")
    ai_provider: str = os.getenv("AI_PROVIDER", "groq").lower()
    ai_api_key: str = os.getenv("AI_API_KEY", "")
    ai_model: str = os.getenv("AI_MODEL", "llama3-8b-8192")
    ollama_host: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3")
    port: int = int(os.getenv("PORT", "8000"))
    auto_notify: bool = os.getenv("AUTO_NOTIFY", "true").lower() == "true"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///data/warwatch.db")
    telethon_session_name: str = os.getenv("TELETHON_SESSION_NAME", "warwatch")


settings = Settings()
