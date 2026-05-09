"""
Technical indicators and signal detectors.

Each detector is a pure function on an OHLCV DataFrame. To add new alert
types (EMA crossover, OI surge, volume spike, funding-rate filter, etc.)
implement a new `detect_*` function below and call it from `scanner.py`.
"""

from __future__ import annotations

import pandas as pd


# --------------------------------------------------------------------------- #
# Bollinger Bands
# --------------------------------------------------------------------------- #
def bollinger_bands(
    close: pd.Series,
    length: int = 20,
    std_mult: float = 2.0,
) -> pd.DataFrame:
    """Classic Bollinger Bands.

    Uses population standard deviation (ddof=0) to match TradingView's
    `stdev()` / TA-Lib's STDDEV behaviour. Don't switch to ddof=1 unless
    you also re-tune the `std_mult`.
    """
    middle = close.rolling(window=length, min_periods=length).mean()
    std = close.rolling(window=length, min_periods=length).std(ddof=0)
    upper = middle + std_mult * std
    lower = middle - std_mult * std
    return pd.DataFrame({"middle": middle, "upper": upper, "lower": lower})


def detect_upper_breakout(
    df: pd.DataFrame,
    length: int = 20,
    std_mult: float = 2.0,
) -> dict | None:
    """Detect a confirmed close-based breakout above the upper Bollinger band.

    Trigger:
        prev_close <= prev_upper  AND  curr_close > curr_upper

    `curr` is the latest entry in `df`; for live klines this is the
    currently forming candle. Returns a dict of breakout details or None.
    """
    if len(df) < length + 1:
        return None

    bb = bollinger_bands(df["close"], length=length, std_mult=std_mult)

    prev_close = df["close"].iloc[-2]
    prev_upper = bb["upper"].iloc[-2]
    curr_close = df["close"].iloc[-1]
    curr_upper = bb["upper"].iloc[-1]

    if pd.isna(prev_upper) or pd.isna(curr_upper):
        return None

    if prev_close <= prev_upper and curr_close > curr_upper:
        return {
            "price": float(curr_close),
            "upper": float(curr_upper),
            "middle": float(bb["middle"].iloc[-1]),
            "lower": float(bb["lower"].iloc[-1]),
            "candle_open_time": df["open_time"].iloc[-1],
        }
    return None


# --------------------------------------------------------------------------- #
# === Add new signal detectors below ===
# --------------------------------------------------------------------------- #
# def detect_ema_crossover(df: pd.DataFrame, fast: int = 9, slow: int = 21) -> dict | None:
#     ...
#
# def detect_volume_spike(df: pd.DataFrame, lookback: int = 20, mult: float = 3.0) -> dict | None:
#     ...
#
# def detect_oi_surge(oi_series: pd.Series, lookback: int = 12, pct: float = 5.0) -> dict | None:
#     ...
