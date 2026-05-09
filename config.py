"""
Configuration for the Bollinger Breakout Alert Bot.

All tunable parameters live here. Pulls secrets from a `.env` file via
python-dotenv so credentials never end up in source.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Secrets (loaded from .env)
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN: str | None = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID: str | None = os.getenv("TELEGRAM_CHAT_ID")

# ---------------------------------------------------------------------------
# Binance Futures REST endpoint
# ---------------------------------------------------------------------------
BINANCE_FUTURES_BASE: str = "https://fapi.binance.com"

# ---------------------------------------------------------------------------
# Universe selection
# ---------------------------------------------------------------------------
TOP_N: int = 100                # rank top-N USDT perps by USD open interest
UNIVERSE_REFRESH_INTERVAL: int = 3600  # seconds; refresh top-N hourly

# ---------------------------------------------------------------------------
# Market data
# ---------------------------------------------------------------------------
KLINE_INTERVAL: str = "1h"
KLINE_LIMIT: int = 100          # 100 hourly candles is enough for BB(20)

# ---------------------------------------------------------------------------
# Bollinger Bands
# ---------------------------------------------------------------------------
BB_LENGTH: int = 20
BB_STD: float = 2.0

# ---------------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------------
SCAN_INTERVAL_SECONDS: int = 300        # full scan every 5 minutes
REQUEST_THROTTLE_SECONDS: float = 0.05  # 50 ms between Binance HTTP calls
HTTP_TIMEOUT_SECONDS: int = 10

# ---------------------------------------------------------------------------
# Alert dedup cache
# ---------------------------------------------------------------------------
ALERT_CACHE_TTL_SECONDS: int = 24 * 3600  # keep alert keys 24h


def validate() -> None:
    """Fail fast at startup if required env vars are missing."""
    missing = [
        name for name, val in {
            "TELEGRAM_BOT_TOKEN": TELEGRAM_BOT_TOKEN,
            "TELEGRAM_CHAT_ID": TELEGRAM_CHAT_ID,
        }.items() if not val
    ]
    if missing:
        raise EnvironmentError(
            f"Missing required environment variables: {', '.join(missing)}. "
            "Copy .env.example to .env and fill them in."
        )
