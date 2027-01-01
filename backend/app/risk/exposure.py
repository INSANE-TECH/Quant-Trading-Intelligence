"""Day 7: Risk Management Engine - position and exposure tracking.

Tracks gross/short exposure, sector/currency concentration, and
real-time position updates for risk validation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple
from datetime import datetime, date, timezone, timedelta


@dataclass
class PositionExposure:
    """Tracks exposure for a single symbol/position."""

    symbol: str
    quantity: float = 0.0
    entry_price: float = 0.0
    market_value: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0

    def update(self, price: float, quantity_change: float = 0.0) -> None:
        """Update position with new market price and quantity change.

        Correctly handles weighted-average entry price for both long and short
        additions, partial closes, and position reversals. Never produces
        negative or enormous entry prices.
        """
        old_qty = self.quantity
        new_qty = old_qty + quantity_change

        if quantity_change == 0:
            # Pure mark-to-market: keep entry price, update market value.
            self.market_value = old_qty * price
            return

        if old_qty == 0:
            self.entry_price = price
        elif (old_qty > 0 and quantity_change > 0) or (old_qty < 0 and quantity_change < 0):
            # Adding to an existing position in the same direction: VWAP.
            total_cost = abs(old_qty) * self.entry_price + abs(quantity_change) * price
            denom = abs(old_qty) + abs(quantity_change)
            self.entry_price = total_cost / denom if denom > 0 else price
        elif abs(quantity_change) > abs(old_qty):
            # Closing and reversing: new position entry is the trade price.
            self.entry_price = price
        # else partial close: entry price unchanged.

        self.quantity = new_qty
        if new_qty == 0:
            self.entry_price = 0.0
        self.market_value = new_qty * price

    def add_position(self, price: float, quantity: float) -> None:
        """Convenience wrapper: add quantity to this position."""
        self.update(price, quantity)

    def remove_position(self, price: float, quantity: float) -> None:
        """Convenience wrapper: remove quantity from this position."""
        self.update(price, -quantity)


@dataclass
class SectorCurrencyExposure:
    """Tracks sector and currency exposure aggregates."""

    sector_exposure: Dict[str, float] = field(default_factory=dict)
    currency_exposure: Dict[str, float] = field(default_factory=dict)

    def add_position(self, symbol: str, price: float, quantity: float,
                     sector_map: Dict[str, str], currency_map: Dict[str, str]) -> None:
        """Add position exposure to sector/currency tallies.

        For both long and short positions, we track the absolute market value
        as the exposure amount. Short positions reduce net exposure but still
        contribute to gross sector/currency concentration.
        """
        mkt_value = price * abs(quantity)  # Use absolute value for exposure tracking

        sector = sector_map.get(symbol)
        if sector:
            self.sector_exposure[sector] = self.sector_exposure.get(sector, 0.0) + mkt_value

        currency = currency_map.get(symbol)
        if currency:
            self.currency_exposure[currency] = self.currency_exposure.get(currency, 0.0) + mkt_value

    def remove_position(self, symbol: str, price: float, quantity: float,
                        sector_map: Dict[str, str], currency_map: Dict[str, str]) -> None:
        """Remove position exposure from sector/currency tallies.

        Uses absolute market value to correctly unwind the exposure added
        by add_position(), regardless of whether the position was long or short.
        """
        mkt_value = price * abs(quantity)  # Use absolute value for exposure tracking

        sector = sector_map.get(symbol)
        if sector:
            self.sector_exposure[sector] = max(0.0, self.sector_exposure.get(sector, 0.0) - mkt_value)

        currency = currency_map.get(symbol)
        if currency:
            self.currency_exposure[currency] = max(0.0, self.currency_exposure.get(currency, 0.0) - mkt_value)


@dataclass
class PortfolioExposure:
    """Aggregate portfolio exposure state."""

    gross_long_exposure: float = 0.0
    gross_short_exposure: float = 0.0
    net_exposure: float = 0.0

    sector_exposure: Dict[str, float] = field(default_factory=dict)
    currency_exposure: Dict[str, float] = field(default_factory=dict)

    positions: Dict[str, PositionExposure] = field(default_factory=dict)

    def update_position(self, symbol: str, price: float, quantity: float,
                        sector_map: Dict[str, str], currency_map: Dict[str, str]) -> None:
        """Update or add a position and recalculate aggregate exposures."""
        if symbol in self.positions:
            pos = self.positions[symbol]
            old_mkt_value = pos.market_value
            old_qty = pos.quantity
            # Remove old sector/currency tally before re-adding to avoid double counting.
            self._remove_sector_currency(symbol, old_mkt_value, sector_map, currency_map)
            pos.update(price, quantity)
            # Recompute market value contribution delta for gross/net handled below.
        else:
            pos = PositionExposure(symbol=symbol)
            self.positions[symbol] = pos
            pos.update(price, quantity)

        # Add new sector/currency tally.
        self._add_sector_currency(symbol, pos.market_value, sector_map, currency_map)

        # Recalculate gross/net exposures.
        self.gross_long_exposure = 0.0
        self.gross_short_exposure = 0.0
        self.net_exposure = 0.0

        for p in self.positions.values():
            if p.quantity > 0:
                self.gross_long_exposure += abs(p.market_value)
                self.net_exposure += abs(p.market_value)
            elif p.quantity < 0:
                self.gross_short_exposure += abs(p.market_value)
                self.net_exposure -= abs(p.market_value)

        # Clean up zero positions.
        for sym in [s for s, p in self.positions.items() if p.quantity == 0]:
            del self.positions[sym]

    def _add_sector_currency(self, symbol: str, mkt_value: float,
                             sector_map: Dict[str, str], currency_map: Dict[str, str]) -> None:
        """Add sector/currency exposure using absolute market value.

        Both long and short positions contribute to sector/currency concentration
        (gross exposure), even though short positions reduce net exposure.
        """
        abs_mkt_value = abs(mkt_value)
        sector = sector_map.get(symbol)
        if sector:
            self.sector_exposure[sector] = self.sector_exposure.get(sector, 0.0) + abs_mkt_value
        currency = currency_map.get(symbol)
        if currency:
            self.currency_exposure[currency] = self.currency_exposure.get(currency, 0.0) + abs_mkt_value

    def _remove_sector_currency(self, symbol: str, mkt_value: float,
                               sector_map: Dict[str, str], currency_map: Dict[str, str]) -> None:
        """Remove sector/currency exposure using absolute market value."""
        abs_mkt_value = abs(mkt_value)
        sector = sector_map.get(symbol)
        if sector:
            self.sector_exposure[sector] = max(0.0, self.sector_exposure.get(sector, 0.0) - abs_mkt_value)
        currency = currency_map.get(symbol)
        if currency:
            self.currency_exposure[currency] = max(0.0, self.currency_exposure.get(currency, 0.0) - abs_mkt_value)

    def clear_position(self, symbol: str, price: float, sector_map: Dict[str, str],
                       currency_map: Dict[str, str]) -> None:
        """Remove a position entirely and recalculate exposures."""
        if symbol in self.positions:
            pos = self.positions[symbol]
            self._remove_sector_currency(symbol, pos.market_value, sector_map, currency_map)
            del self.positions[symbol]

            self.gross_long_exposure = 0.0
            self.gross_short_exposure = 0.0
            self.net_exposure = 0.0

            for p in self.positions.values():
                if p.quantity > 0:
                    self.gross_long_exposure += abs(p.market_value)
                    self.net_exposure += abs(p.market_value)
                elif p.quantity < 0:
                    self.gross_short_exposure += abs(p.market_value)
                    self.net_exposure -= abs(p.market_value)

    def update_exposures_from_positions(self) -> None:
        """Recalculate gross/short/net from current positions."""
        self.gross_long_exposure = 0.0
        self.gross_short_exposure = 0.0
        self.net_exposure = 0.0

        for p in self.positions.values():
            if p.quantity > 0:
                self.gross_long_exposure += abs(p.market_value)
                self.net_exposure += abs(p.market_value)
            elif p.quantity < 0:
                self.gross_short_exposure += abs(p.market_value)
                self.net_exposure -= abs(p.market_value)


@dataclass
class RiskTrackingState:
    """Current risk tracking state for validation pipeline."""

    equity: float = 100_000.0
    peak_equity: float = 100_000.0
    daily_realized_pnl: float = 0.0
    weekly_realized_pnl: float = 0.0
    monthly_realized_pnl: float = 0.0
    exposure: PortfolioExposure = field(default_factory=PortfolioExposure)
    drawdown_pct: float = 0.0
    days_since_last_win: int = 0
    days_since_last_loss: int = 0
    unrealized_pnl: float = 0.0
    price_marks: Dict[str, float] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Period-based drawdown tracking fields (explicit period metadata)
    # These fields enable unambiguous period-boundary detection without inference
    period_peak_equity: float = 0.0         # Peak equity for the current period
    period_identifier: str = ""             # Period identifier: "YYYY-MM-DD", "YYYY-WWW", or "YYYY-MM"
    period_reset_period: str = "daily"      # "daily", "weekly", or "monthly"

    # Halt recovery acknowledgement fields (Issue 3)
    # Separate acknowledgements for lifetime and period drawdown halts
    lifetime_halt_acknowledged: bool = False
    period_halt_acknowledged: bool = False

    @property
    def effective_equity(self) -> float:
        return self.equity + self.unrealized_pnl