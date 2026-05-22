# ema_utils.py
"""Utility module providing a high‑precision EMA calculation.

The function :func:`calculate_ema` accepts a list of numeric values (floats or Decimals)
and a period, and returns a list of EMA values with increased precision using the
Decimal type. It mirrors the behavior of pandas' ``ewm(...).mean()`` but avoids the
loss of precision that can accumulate with floating‑point arithmetic.
"""

from decimal import Decimal, getcontext
from typing import List

# Set a high precision for Decimal arithmetic (default 28 is often enough)
getcontext().prec = 28


def calculate_ema(series: List[float], period: int) -> List[float]:
    """Calculate Exponential Moving Average using Decimal arithmetic.

    Parameters
    ----------
    series: List[float]
        Input price series.
    period: int
        EMA period (span).

    Returns
    -------
    List[float]
        EMA values corresponding to each input point, matching pandas' ewm(adjust=False).
    """
    if period <= 0:
        raise ValueError("EMA period must be positive")
    multiplier = Decimal(2) / Decimal(period + 1)
    ema: List[float] = []
    # Initialize EMA with the first price
    prev_ema: Decimal = Decimal(str(series[0]))
    ema.append(float(prev_ema))
    # Compute EMA for remaining points
    for price in series[1:]:
        d_price = Decimal(str(price))
        prev_ema = (d_price - prev_ema) * multiplier + prev_ema
        ema.append(float(prev_ema))
    return ema
