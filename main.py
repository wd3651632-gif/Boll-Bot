"""
Bollinger Breakout Alert Bot - entry point.

Continuously scans the top-100 Binance USDT perpetual futures (ranked by
USD open interest) every 5 minutes and posts a Telegram alert whenever the
current 1H candle closes above its upper Bollinger Band(20, 2).

Run:
    python main.py
"""

from __future__ import annotations

import logging
import signal
import sys
import time

import config
from alert_cache import AlertCache
from binance_client import BinanceFuturesClient
from scanner import scan_symbol, select_top_universe
from telegram_client import TelegramClient


# --------------------------------------------------------------------------- #
# Logging
# --------------------------------------------------------------------------- #
def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )
    # Quiet down libraries that are noisy at INFO.
    logging.getLogger("urllib3").setLevel(logging.WARNING)


# --------------------------------------------------------------------------- #
# Graceful shutdown
# --------------------------------------------------------------------------- #
_running = True


def _handle_signal(signum, _frame) -> None:
    global _running
    logging.getLogger("main").info("Received signal %s, shutting down...", signum)
    _running = False


# --------------------------------------------------------------------------- #
# Main loop
# --------------------------------------------------------------------------- #
def main() -> None:
    setup_logging()
    log = logging.getLogger("main")
    config.validate()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    binance = BinanceFuturesClient()
    telegram = TelegramClient(config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID)
    cache = AlertCache()

    telegram.send_message("✅ Bollinger Alert Bot started.")
    log.info("Bollinger Alert Bot started.")

    universe: list[str] = []
    last_universe_refresh = 0.0

    while _running:
        cycle_start = time.time()
        try:
            # Refresh top-N occasionally; OI rankings shift slowly.
            if (
                not universe
                or (cycle_start - last_universe_refresh) > config.UNIVERSE_REFRESH_INTERVAL
            ):
                log.info("Refreshing top-%d universe by USD open interest...", config.TOP_N)
                universe = select_top_universe(binance, top_n=config.TOP_N)
                last_universe_refresh = cycle_start

            log.info("Scanning %d symbols for Bollinger breakouts...", len(universe))
            scanned = 0
            for sym in universe:
                if not _running:
                    break
                try:
                    scan_symbol(binance, telegram, cache, sym)
                    scanned += 1
                except Exception as e:
                    # One bad symbol must never kill the whole loop.
                    log.warning("Error scanning %s: %s", sym, e)
            log.info("Scan complete: %d/%d symbols processed.", scanned, len(universe))

        except Exception as e:
            log.exception("Top-level cycle error: %s", e)

        # Sleep the remainder of the 5-minute interval, polling _running so
        # SIGINT/SIGTERM exits within ~1s instead of waiting for the timer.
        elapsed = time.time() - cycle_start
        sleep_for = max(0.0, config.SCAN_INTERVAL_SECONDS - elapsed)
        log.info("Cycle done in %.1fs. Sleeping %.1fs.", elapsed, sleep_for)
        end_at = time.time() + sleep_for
        while _running and time.time() < end_at:
            time.sleep(1)

    log.info("Bot stopped cleanly.")


if __name__ == "__main__":
    main()
