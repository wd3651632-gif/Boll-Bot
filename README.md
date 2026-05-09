# Bollinger Breakout Alert Bot

A production-style Python bot that continuously monitors the **top 100 Binance
USDT perpetual futures** (ranked by USD open interest) and posts a Telegram
alert whenever a 1-hour candle closes **above** its upper Bollinger Band(20, 2).

```
🚨 Bollinger Breakout Alert
Symbol: BTCUSDT
Timeframe: 1H
Price: 104250
Upper Band: 103980

Signal: 1H close broke above Bollinger upper band.
```

---

## Features

- Universe = top 100 USDT-margined perps ranked by `open_interest * mark_price`
- Bollinger Bands(20, 2) computed on 1H klines using population std (TradingView-compatible)
- Confirmed breakout trigger: `prev_close <= prev_upper AND curr_close > curr_upper`
- One alert per symbol per 1H candle (in-memory dedup, 24h TTL)
- 5-minute scan loop with HTTP throttling and 429/418 backoff
- Per-symbol exception isolation - one failure can't kill the loop
- `SIGINT` / `SIGTERM` graceful shutdown
- Modular layout - drop in new exchanges, signals, or filters without rewrites

---

## Project structure

```
bollinger_bot/
├── main.py              # Entry point, scan loop, signal handling
├── config.py            # Env loading + tunable constants
├── binance_client.py    # Binance Futures REST wrapper
├── telegram_client.py   # Telegram Bot API wrapper
├── indicators.py        # Bollinger Bands + breakout detector
├── scanner.py           # Universe selection + per-symbol scan
├── alert_cache.py       # Per-candle dedup cache
├── requirements.txt
├── .env.example
└── README.md
```

---

## Setup

### 1. Python environment

Requires Python 3.11+.

```bash
cd bollinger_bot
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Create a Telegram bot

1. Open Telegram and chat with [@BotFather](https://t.me/BotFather).
2. Send `/newbot`, follow the prompts, and copy the **bot token** it returns.
3. To get your **chat ID**:
   - For a personal chat: send any message to your bot, then visit
     `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` and copy
     `result[0].message.chat.id`.
   - For a group/channel: add the bot to it (give it admin rights in channels),
     post a message, then use the same `getUpdates` URL. Group IDs are negative.

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```
TELEGRAM_BOT_TOKEN=123456789:AAE...
TELEGRAM_CHAT_ID=-1001234567890
```

---

## Run

```bash
python main.py
```

You should see:

```
2026-05-09 13:00:00 [INFO] main: Bollinger Alert Bot started.
2026-05-09 13:00:00 [INFO] main: Refreshing top-100 universe by USD open interest...
2026-05-09 13:00:42 [INFO] scanner: Top 100 universe selected. Aggregate OI: $48,231,...
2026-05-09 13:00:42 [INFO] main: Scanning 100 symbols for Bollinger breakouts...
2026-05-09 13:00:55 [INFO] main: Cycle done in 12.7s. Sleeping 287.3s.
```

The bot also pings Telegram with `✅ Bollinger Alert Bot started.` on launch.

Press `Ctrl-C` to stop; it exits cleanly within ~1 second.

### Run as a background service

Quick option using `nohup`:

```bash
nohup python main.py > bot.log 2>&1 &
```

For real deployments use `systemd`, `supervisord`, Docker, or your preferred process manager.

---

## Tuning

All knobs live in [`config.py`](config.py):

| Constant | Default | Purpose |
|---|---|---|
| `TOP_N` | 100 | Universe size |
| `BB_LENGTH` / `BB_STD` | 20 / 2.0 | Bollinger Bands params |
| `KLINE_INTERVAL` | `"1h"` | Candle timeframe |
| `SCAN_INTERVAL_SECONDS` | 300 | Loop period |
| `REQUEST_THROTTLE_SECONDS` | 0.05 | Sleep between Binance HTTP calls |
| `UNIVERSE_REFRESH_INTERVAL` | 3600 | How often to re-rank top-N |
| `ALERT_CACHE_TTL_SECONDS` | 86400 | Dedup key retention |

---

## Extending

The codebase is structured so common upgrades are local edits:

- **New signal types** (EMA cross, OI surge, volume spike) → add a
  `detect_*` function in `indicators.py`, then a corresponding
  `scan_symbol_*` helper in `scanner.py` and call it from the loop in
  `main.py`. Reuse `AlertCache` with a key prefix per signal type.
- **Funding-rate filters** → fetch `/fapi/v1/fundingRate` in
  `binance_client.py` and gate alerts on it inside `scan_symbol`.
- **Multi-timeframe** → parameterise `KLINE_INTERVAL` and run the scan
  for each TF; include the TF in the dedup key.
- **Bybit / OKX** → add `bybit_client.py` / `okx_client.py` exposing
  the same method signatures as `BinanceFuturesClient` and pass any
  client into `scan_symbol`.
- **TradingView webhook** → add a `webhook_client.py` alongside
  `telegram_client.py` and have the scanner fan out to both.
- **Persistent dedup** → swap `AlertCache` for a SQLite/Redis-backed
  implementation with the same `has` / `add` interface.

---

## Notes & caveats

- The bot uses the **currently forming** 1H candle as "current". This gives
  intra-hour alerts but means the trigger can flip on/off until the candle
  closes. Dedup ensures you only get the first alert per candle.
- Binance's `/fapi/v1/openInterest` returns OI in **base coin units**;
  multiplying by mark price yields USD notional.
- This is a monitoring tool, not a strategy. No order placement.
