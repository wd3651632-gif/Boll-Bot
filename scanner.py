"""
Scanner: universe selection + per-symbol breakout detection + alerting.

This module orchestrates a single scan cycle. The entry point `main.py`
calls `select_top_universe` periodically and `scan_symbol` for each symbol.
"""

from __future__ import annotations

import logging

import pandas as pd

from alert_cache import AlertCache
from binance_client import BinanceFuturesClient
from config import BB_LENGTH, BB_STD, KLINE_INTERVAL, KLINE_LIMIT, TOP_N
from indicators import detect_upper_breakout
from telegram_client import TelegramClient

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Universe selection
# --------------------------------------------------------------------------- #
def select_top_universe(
    client: BinanceFuturesClient,
    top_n: int = TOP_N,
) -> list[str]:
    """Return the top-N USDT perp symbols ranked by USD open interest.

    `open_interest_usd = openInterest_in_base_coin * markPrice`.
    """
    symbols = client.get_perpetual_usdt_symbols()
    logger.info("Found %d tradable USDT perpetuals.", len(symbols))

    # Mark prices come in a single batched call.
    mark_prices = client.get_all_mark_prices()
    logger.info("Fetched mark prices for %d symbols.", len(mark_prices))

    rows: list[dict] = []
    for i, sym in enumerate(symbols, start=1):
        try:
            oi = client.get_open_interest(sym)
            mp = mark_prices.get(sym)
            if mp is None or oi <= 0:
                continue
            rows.append({
                "symbol": sym,
                "oi": oi,
                "mark_price": mp,
                "oi_usd": oi * mp,
            })
        except Exception as e:  # never let one bad symbol kill the cycle
            logger.warning("Skipping %s during universe selection: %s", sym, e)

        if i % 50 == 0:
            logger.info("Universe progress: %d/%d", i, len(symbols))

    if not rows:
        logger.error("No symbols with valid OI/mark price - universe is empty.")
        return []

    df = (
        pd.DataFrame(rows)
        .sort_values("oi_usd", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )
    logger.info(
        "Top %d universe selected. Aggregate OI: $%s",
        len(df), f"{df['oi_usd'].sum():,.0f}",
    )
    return df["symbol"].tolist()


# --------------------------------------------------------------------------- #
# Alert formatting + cache key
# --------------------------------------------------------------------------- #
def format_alert(symbol: str, price: float, upper: float) -> str:
    """HTML-formatted Telegram message body."""
    return (
        "🚨 <b>Bollinger Breakout Alert</b>\n"
        f"Symbol: <b>{symbol}</b>\n"
        "Timeframe: 1H\n"
        f"Price: {price:.6g}\n"
        f"Upper Band: {upper:.6g}\n\n"
        "Signal: 1H close broke above Bollinger upper band."
    )


def candle_key(symbol: str, candle_open_time: pd.Timestamp) -> str:
    """Dedup cache key, e.g. 'BTCUSDT-2026-05-09-13'."""
    ts = candle_open_time.tz_convert("UTC") if candle_open_time.tzinfo else candle_open_time
    return f"{symbol}-{ts.strftime('%Y-%m-%d-%H')}"


# --------------------------------------------------------------------------- #
# Per-symbol scan
# --------------------------------------------------------------------------- #
def scan_symbol(
    client: BinanceFuturesClient,
    telegram: TelegramClient,
    cache: AlertCache,
    symbol: str,
) -> None:
    """Pull klines for `symbol`, detect a breakout, alert if new."""
    df = client.get_klines(symbol, interval=KLINE_INTERVAL, limit=KLINE_LIMIT)
    breakout = detect_upper_breakout(df, length=BB_LENGTH, std_mult=BB_STD)
    if not breakout:
        return

    key = candle_key(symbol, breakout["candle_open_time"])
    if cache.has(key):
        logger.debug("Already alerted for %s (skipping).", key)
        return

    msg = format_alert(symbol, breakout["price"], breakout["upper"])
    logger.info(
        "BREAKOUT %s | price=%.6g upper=%.6g candle=%s",
        symbol, breakout["price"], breakout["upper"], key,
    )
    if telegram.send_message(msg):
        cache.add(key)
    else:
        logger.warning("Alert send failed for %s; not caching key.", symbol)


# --------------------------------------------------------------------------- #
# === Future scan steps can be plugged in here ===
# --------------------------------------------------------------------------- #
# Examples:
#   - scan_symbol_ema_cross(...)
#   - scan_symbol_volume_spike(...)
#   - scan_symbol_oi_surge(...)
# Have main.py iterate `for sym in universe` and call each scanner you want
# active. Each should reuse the same AlertCache with its own key prefix
# (e.g. f"EMA-{symbol}-...") to keep dedup independent per signal type.
