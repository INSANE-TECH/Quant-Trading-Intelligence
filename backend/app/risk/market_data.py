"""Day 7: Market data interface for unrealised P&L computation.

Keeps market-data retrieval separate from risk calculations. Risk engine
never fabricates prices; missing/stale/invalid marks raise a defined
error rather than being silently treated as zero unrealised loss.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional, Protocol, Mapping


class MarketDataError(Exception):
    """Raised when a required market price is missing/stale/invalid."""


@dataclass
class PriceQuote:
    symbol: str
    price: float
    as_of: datetime
    stale_after_seconds: int = 300

    def is_valid(self, now: Optional[datetime] = None) -> bool:
        if self.price is None or self.price <= 0:
            return False
        if now is None:
            now = datetime.now(timezone.utc)
        if self.as_of.tzinfo is None:
            as_of = self.as_of.replace(tzinfo=timezone.utc)
        else:
            as_of = self.as_of
        age = (now - as_of).total_seconds()
        if age < 0:
            return False
        return age <= self.stale_after_seconds


class MarketDataProvider(Protocol):
    def get_price(self, symbol: str) -> Optional[PriceQuote]: ...
    def get_prices(self, symbols) -> Mapping[str, Optional[PriceQuote]]: ...


@dataclass
class InMemoryMarketDataProvider:
    quotes: Dict[str, PriceQuote] = None

    def __post_init__(self):
        if self.quotes is None:
            self.quotes = {}

    def get_price(self, symbol: str) -> Optional[PriceQuote]:
        return self.quotes.get(symbol)

    def get_prices(self, symbols):
        return {s: self.quotes.get(s) for s in symbols}


def compute_unrealized_pnl(
    positions: Dict[str, dict],
    provider: MarketDataProvider,
    now: Optional[datetime] = None,
    strict: bool = True,
) -> float:
    """Compute unrealised P&L from open positions and market marks.

    Long: (mark - entry) * qty
    Short: (entry - mark) * |qty|

    If strict and a mark is missing/stale/invalid, raises MarketDataError.
    If not strict, skips that position (caller must handle missing data).
    Never fabricates a price.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    total = 0.0
    for symbol, pos in (positions or {}).items():
        qty = float(pos.get("quantity", 0.0))
        if qty == 0:
            continue
        entry = float(pos.get("entry_price", 0.0))
        if entry <= 0:
            if strict:
                raise MarketDataError(f"invalid entry price for {symbol}")
            continue
        quote = provider.get_price(symbol)
        if quote is None or not quote.is_valid(now):
            if strict:
                raise MarketDataError(f"missing/stale/invalid mark for {symbol}")
            continue
        mark = quote.price
        if qty > 0:
            total += (mark - entry) * qty
        else:
            total += (entry - mark) * abs(qty)
    return total


def apply_marks_to_state(state, positions, provider, now=None, strict=True):
    """Set state.unrealized_pnl and state.price_marks from a provider.

    Raises MarketDataError on missing/stale/invalid marks when strict=True.
    """
    pnl = compute_unrealized_pnl(positions, provider, now=now, strict=strict)
    state.unrealized_pnl = pnl
    # record marks
    marks = {}
    for symbol in (positions or {}):
        q = provider.get_price(symbol)
        if q is not None and q.is_valid(now or datetime.now(timezone.utc)):
            marks[symbol] = q.price
    state.price_marks = marks
    return pnl


def compute_unrealized_pnl_from_marks(
    positions: Dict[str, dict],
    price_marks: Dict[str, float],
    now: Optional[datetime] = None,
    strict: bool = True,
) -> float:
    """Compute unrealised P&L from open positions and a dict of price marks.

    This is a convenience wrapper that accepts a simple dict of price marks
    instead of a MarketDataProvider. Useful when price data has already been
    fetched and validated externally.

    Long: (mark - entry) * qty
    Short: (entry - mark) * |qty|

    If strict and a mark is missing, raises MarketDataError.
    If not strict, skips that position.
    Never fabricates a price.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    total = 0.0
    for symbol, pos in (positions or {}).items():
        qty = float(pos.get("quantity", 0.0)) if isinstance(pos, dict) else float(getattr(pos, "quantity", 0.0))
        if qty == 0:
            continue
        entry = float(pos.get("entry_price", 0.0)) if isinstance(pos, dict) else float(getattr(pos, "entry_price", 0.0))
        if entry <= 0:
            if strict:
                raise MarketDataError(f"invalid entry price for {symbol}")
            continue
        mark = price_marks.get(symbol) if price_marks else None
        if mark is None or mark <= 0:
            if strict:
                raise MarketDataError(f"missing mark for {symbol}")
            continue
        if qty > 0:
            total += (mark - entry) * qty
        else:
            total += (entry - mark) * abs(qty)
    return total