"""Display formatting helpers (Indian rupee grouping, percentages)."""
from __future__ import annotations

import math


def inr(x: float | None, decimals: int = 0) -> str:
    """Indian digit grouping: 1000000 -> ₹10,00,000."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    neg = x < 0
    x = abs(x)
    whole = int(round(x)) if decimals == 0 else int(x)
    frac = f"{x - int(x):.{decimals}f}"[1:] if decimals else ""
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("-" if neg else "") + "₹" + s + frac


def pct(x: float | None, decimals: int = 2) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    return f"{x * 100:.{decimals}f}%"


def num(x: float | None, decimals: int = 3) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    return f"{x:.{decimals}f}"


def short(symbol: str) -> str:
    return symbol.replace(".NS", "").replace(".BO", "")
