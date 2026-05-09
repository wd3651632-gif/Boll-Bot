"""
Binance USDT-M Futures public REST client.

Only the endpoints needed by the bot are wrapped:
    - /fapi/v1/exchangeInfo
    - /fapi/v1/openInterest
    - /fapi/v1/premiumIndex   (batched for all symbols)
    - /fapi/v1/klines

The client throttles every request and handles 429/418 rate-limit responses
with the server-suggested backoff.

Future extension: add a sibling client (e.g. `bybit_client.py`) exposing the
same method names to plug new exchanges into the scanner with minimal code
changes.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import pandas as pd
import requests

from config import (
    BINANCE_FUTURES_BASE,
    HTTP_TIMEOUT_SECONDS,
    REQUEST_THROTTLE_SECONDS,
)

logger = logging.getLogger(__name__)


class BinanceFuturesClient:
    """Lightweight requests-based client for Binance USDT-M Futures."""

    def __init__(
        self,
        base_url: str = BINANCE_FUTURES_BASE,
        throttle: float = REQUEST_THROTTLE_SECONDS,
        timeout: int = HTTP_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = base_url
        self.throttle = throttle
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "BollingerAlertBot/1.0"})

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET wrapper with throttling + rate-limit handling."""
        url = f"{self.base_url}{path}"
        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
        finally:
            # Throttle even on failure to avoid hammering during outages.
            time.sleep(self.throttle)

        if resp.status_code in (418, 429):
            retry_after = int(resp.headers.get("Retry-After", "5"))
            logger.warning(
                "Binance rate-limit hit (status=%s). Sleeping %ss.",
                resp.status_code, retry_after,
            )
            time.sleep(retry_after)

        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------ #
    # Public endpoints
    # ------------------------------------------------------------------ #
    def get_perpetual_usdt_symbols(self) -> list[str]:
        """Return all USDT-margined PERPETUAL contracts in TRADING status."""
        data = self._get("/fapi/v1/exchangeInfo")
        symbols: list[str] = []
        for s in data.get("symbols", []):
            if (
                s.get("contractType") == "PERPETUAL"
                and s.get("quoteAsset") == "USDT"
                and s.get("status") == "TRADING"
            ):
                symbols.append(s["symbol"])
        return symbols

    def get_open_interest(self, symbol: str) -> float:
        """Open interest in *base coin* units (e.g. BTC for BTCUSDT)."""
        data = self._get("/fapi/v1/openInterest", {"symbol": symbol})
        return float(data["openInterest"])

    def get_all_mark_prices(self) -> dict[str, float]:
        """Single call returns mark prices for every symbol."""
        data = self._get("/fapi/v1/premiumIndex")
        return {item["symbol"]: float(item["markPrice"]) for item in data}

    def get_klines(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> pd.DataFrame:
        """Return OHLCV klines as a typed pandas DataFrame indexed naturally.

        The newest entry (`iloc[-1]`) is the *currently forming* candle.
        """
        data = self._get(
            "/fapi/v1/klines",
            {"symbol": symbol, "interval": interval, "limit": limit},
        )
        cols = [
            "open_time", "open", "high", "low", "close", "volume",
            "close_time", "quote_volume", "trades",
            "taker_buy_base", "taker_buy_quote", "ignore",
        ]
        df = pd.DataFrame(data, columns=cols)

        for c in ("open", "high", "low", "close", "volume", "quote_volume"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
        df["close_time"] = pd.to_datetime(df["close_time"], unit="ms", utc=True)
        return df
