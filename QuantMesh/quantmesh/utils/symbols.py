"""Ticker helpers."""
from __future__ import annotations

import re

_SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9&\-]{0,19}(\.NS|\.BO)?$")


class InvalidTickerError(ValueError):
    pass


def normalize_symbol(symbol: str) -> str:
    """Normalise user input to a Yahoo NSE ticker, e.g. 'reliance' -> 'RELIANCE.NS'."""
    if symbol is None:
        raise InvalidTickerError("Ticker is empty.")
    s = symbol.strip().upper().replace(" ", "")
    if not s:
        raise InvalidTickerError("Ticker is empty.")
    if s.startswith("^"):
        raise InvalidTickerError("Index symbols cannot be portfolio constituents.")
    if not (s.endswith(".NS") or s.endswith(".BO")):
        s = f"{s}.NS"
    if not _SYMBOL_RE.match(s):
        raise InvalidTickerError(f"'{symbol}' is not a valid NSE/BSE ticker format.")
    return s


def file_stem(symbol: str) -> str:
    """Filesystem/SQL-safe stem: 'M&M.NS' -> 'M_AND_M', 'BAJAJ-AUTO.NS' -> 'BAJAJ_AUTO', '^NSEI' -> 'NIFTY50'."""
    if symbol == "^NSEI":
        return "NIFTY50"
    stem = symbol.replace(".NS", "").replace(".BO", "_BSE")
    return stem.replace("&", "_AND_").replace("-", "_")


def display_name(symbol: str) -> str:
    return symbol.replace(".NS", "").replace(".BO", "")
