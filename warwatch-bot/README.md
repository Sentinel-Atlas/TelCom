# WarWatch Bot

WarWatch Bot is a local Telegram bot + web portal that monitors selected Telegram channels, stores posts in SQLite, and generates conflict news summaries using free AI providers (Groq, Gemini, or local Ollama).

## Prerequisites

- Python 3.11+
- `pip`
- Telegram account
- Optional: [Ollama](https://ollama.com/) for fully local AI inference

## Get Required Credentials

### 1) Telegram Bot Token (BotFather)

1. Open Telegram and start chat with [@BotFather](https://t.me/BotFather)
2. Run `/newbot`
3. Choose bot name and username
4. Copy the generated bot token

### 2) Telegram API ID + Hash (Telethon)

1. Visit [my.telegram.org](https://my.telegram.org/)
2. Log in with your Telegram phone number
3. Go to **API development tools**
4. Create an app and copy `api_id` + `api_hash`

### 3) Groq Free API Key

1. Visit [console.groq.com](https://console.groq.com/)
2. Create account and generate API key
3. Use model like `llama3-8b-8192` or `mixtral-8x7b-32768`

### 4) Gemini Free API Key

1. Visit [Google AI Studio](https://aistudio.google.com/)
2. Create API key
3. Use model like `gemini-1.5-flash`

### 5) Ollama Local Setup (optional)

1. Install from [ollama.com](https://ollama.com/)
2. Pull a model:
   - `ollama pull llama3`
   - or `ollama pull mistral`
3. Keep Ollama running (`http://localhost:11434`)

## Setup

```bash
cd warwatch-bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Fill `.env` values:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_USER_ID`
- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `AI_PROVIDER` (`groq`, `gemini`, or `ollama`)
- `AI_API_KEY` (not needed for Ollama)
- `AI_MODEL`

## Run

```bash
uvicorn backend.main:app --reload --port 8000
```

Open:

- <http://localhost:8000>

## How to Use

1. Open Settings tab and save credentials/provider.
2. Add Telegram channels in Channels tab.
3. Use **Scan All Now** or **Generate Summary**.
4. Use Search tab for keyword summaries (supports Farsi and English).
5. In Telegram bot chat:
   - `/summary24`
   - `/summary48`
   - `/search Kyiv`
   - `/channels`
   - `/status`

## Notes

- SQLite database is stored at `data/warwatch.db`.
- Telethon session is stored as `warwatch.session` in project root.
- Summaries auto-refresh in the portal every 30 seconds.
