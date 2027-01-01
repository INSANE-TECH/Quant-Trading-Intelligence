"""Day 8: Paper Trading Engine - Portfolio and Position Management.

Real-time mark-to-market, unrealized/realized P&L, long/short positions,
VWAP entry price, sector/currency exposure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Any, Callable
from collections import defaultdict
import threading

from .config import OrderSide, PaperTradingConfig
from .models import (
    Account,
    Position,
    Fill,
    PortfolioSnapshot,
    PriceQuote,
)
from .execution import MarketDataProvider
from .persistence import PaperTradingDatabase


@dataclass
class SectorCurrencyExposure:
    """Sector and currency exposure tracking."""
    sector_exposure: Dict[str, float] = field(default_factory=lambda: defaultdict(float))
    currency_exposure: Dict[str, float] = field(default_factory=lambda: defaultdict(float))

    def add_exposure(self, symbol: str, sector: str, currency: str, market_value: float):
        """Add exposure for a position."""
        self.sector_exposure[sector] += market_value
        self.currency_exposure[currency] += market_value

    def remove_exposure(self, symbol: str, sector: str, currency: str, market_value: float):
        """Remove exposure for a position."""
        self.sector_exposure[sector] -= market_value
        self.currency_exposure[currency] -= market_value
        if abs(self.sector_exposure[sector]) < 1e-10:
            del self.sector_exposure[sector]
        if abs(self.currency_exposure[currency]) < 1e-10:
            del self.currency_exposure[currency]

    def get_sector_exposure(self, sector: str) -> float:
        return self.sector_exposure.get(sector, 0.0)

    def get_currency_exposure(self, currency: str) -> float:
        return self.currency_exposure.get(currency, 0.0)

    def get_top_sectors(self, n: int = 10) -> List[tuple[str, float]]:
        return sorted(self.sector_exposure.items(), key=lambda x: abs(x[1]), reverse=True)[:n]

    def get_top_currencies(self, n: int = 10) -> List[tuple[str, float]]:
        return sorted(self.currency_exposure.items(), key=lambda x: abs(x[1]), reverse=True)[:n]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sector_exposure": dict(self.sector_exposure),
            "currency_exposure": dict(self.currency_exposure),
        }


class PortfolioManager:
    """Manages portfolio state, positions, and P&L calculations."""

    def __init__(
        self,
        config: Optional[PaperTradingConfig] = None,
        market_data: Optional[MarketDataProvider] = None,
        account: Optional[Account] = None,
        sector_map: Optional[Dict[str, str]] = None,
        currency_map: Optional[Dict[str, str]] = None,
    ):
        self.config = config or PaperTradingConfig()
        self.market_data = market_data
        self.sector_map = sector_map or {}
        self.currency_map = currency_map or {}
        self._positions: Dict[str, Position] = {}
        self._lock = threading.RLock()
        self._fill_history: List[Fill] = []
        self._daily_snapshots: List[PortfolioSnapshot] = []
        self._last_snapshot_date: Optional[date] = None
        self._account = account

        # Callbacks
        self.on_position_update: Optional[Callable[[Position], None]] = None
        self.on_fill: Optional[Callable[[Fill], None]] = None

        # Database reference for persistence
        self._database: Optional[PaperTradingDatabase] = None

    @property
    def account(self) -> Account:
        """Get the account, creating a default if needed."""
        if self._account is None:
            self._account = Account(id="default", name="default", cash_balance=Decimal("100000"))
        return self._account

    def initialize_account(self, account: Account) -> None:
        """Initialize or replace the account."""
        with self._lock:
            self._account = account

    def set_database(self, database: PaperTradingDatabase) -> None:
        """Set database reference for persistence."""
        self._database = database

    def restore_from_database(self, account_id: str) -> bool:
        """Restore portfolio state from database on restart."""
        if self._database is None:
            return False

        try:
            with self._lock:
                # Restore positions
                positions = self._database.get_all_positions(account_id, open_only=False)
                self._positions = {p.symbol: p for p in positions}

                # Restore fills
                fills = self._database.get_fills_for_account(account_id, limit=10000)
                self._fill_history = fills

                # Restore snapshots
                snapshots = self._database.get_snapshots(account_id, limit=1000)
                self._daily_snapshots = snapshots
                if snapshots:
                    self._last_snapshot_date = snapshots[-1].timestamp.date() if hasattr(snapshots[-1], 'timestamp') else None

                return True
        except Exception:
            return False

        return False

    def persist_position(self, position: Position) -> bool:
        """Persist a single position to database."""
        if self._database is None:
            return False
        try:
            self._database.upsert_position(position)
            return True
        except Exception:
            return False

    def persist_fill(self, fill: Fill) -> bool:
        """Persist a single fill to database."""
        if self._database is None:
            return False
        try:
            self._database.create_fill(fill)
            return True
        except Exception:
            return False

    def persist_snapshot(self, snapshot: PortfolioSnapshot) -> bool:
        """Persist a portfolio snapshot to database."""
        if self._database is None:
            return False
        try:
            self._database.create_snapshot(snapshot)
            return True
        except Exception:
            return False

    def process_fill(self, account_id: str, fill: Fill) -> Position:
        """Process a fill and update the position. Compatibility method for tests.

        Unlike update_position_from_fill, this method DOES manage cash balance
        for compatibility with tests that expect cash tracking.
        """
        # Verify account matches
        if self.account.id != account_id:
            # Update account if needed
            self._account = Account(id=account_id, name=account_id, cash_balance=Decimal("100000"))

        with self._lock:
            symbol = fill.symbol

            if symbol not in self._positions:
                self._positions[symbol] = Position(
                    account_id=self.account.id,
                    symbol=symbol,
                )

            position = self._positions[symbol]
            position.add_fill(fill)

            # Update sector/currency exposure
            self._update_exposure(position)

            # Update account cash balance (reduce by cost of fill)
            fill_cost = fill.price * fill.quantity + fill.commission
            if fill.side == OrderSide.BUY:
                self.account.cash_balance -= fill_cost
            else:  # SELL
                self.account.cash_balance += fill.price * fill.quantity - fill.commission
            # Ensure cash_balance stays as Decimal
            if isinstance(self.account.cash_balance, float):
                self.account.cash_balance = Decimal(str(self.account.cash_balance))

            # Update account P&L from positions
            self.account.unrealized_pnl = sum(p.unrealized_pnl for p in self._positions.values())
            self.account.realized_pnl = sum(p.realized_pnl for p in self._positions.values())

            self._fill_history.append(fill)

            if self.on_fill:
                self.on_fill(fill)
            if self.on_position_update:
                self.on_position_update(position)

            return position

    def get_position(self, account_id: Optional[str] = None, symbol: Optional[str] = None) -> Optional[Position]:
        """Get position for a symbol (compatibility method with optional account_id)."""
        # Handle both calling conventions: get_position(symbol) or get_position(account_id, symbol)
        if account_id is not None and symbol is None:
            # Called as get_position(symbol) - account_id is actually symbol
            symbol = account_id
            account_id = None
        if symbol is None:
            return None
        with self._lock:
            return self._positions.get(symbol)

    def get_all_positions(self) -> Dict[str, Position]:
        """Get all positions (non-zero only)."""
        with self._lock:
            return {s: p for s, p in self._positions.items() if not p.is_flat}

    def get_all_positions_including_flat(self) -> Dict[str, Position]:
        """Get all positions including flat ones."""
        with self._lock:
            return dict(self._positions)

    def update_position_from_fill(self, fill: Fill) -> Position:
        """Update or create position from a fill.

        Note: This updates positions and P&L only. Cash balance is managed
        by the order manager, not the portfolio.
        """
        with self._lock:
            symbol = fill.symbol

            if symbol not in self._positions:
                self._positions[symbol] = Position(
                    account_id=self.account.id,
                    symbol=symbol,
                )

            position = self._positions[symbol]
            position.add_fill(fill)

            # Update sector/currency exposure
            self._update_exposure(position)

            # Update account unrealized P&L from position's unrealized P&L
            self.account.unrealized_pnl = sum(p.unrealized_pnl for p in self._positions.values())

            # Update account realized P&L from position's realized P&L
            self.account.realized_pnl = sum(p.realized_pnl for p in self._positions.values())

            self._fill_history.append(fill)

            if self.on_fill:
                self.on_fill(fill)
            if self.on_position_update:
                self.on_position_update(position)

            return position

    def _update_exposure(self, position: Position) -> None:
        """Update sector/currency exposure for a position."""
        # This would need symbol metadata - simplified for now
        pass

    def mark_to_market(self, account_id: Optional[str] = None, market_data: Optional[MarketDataProvider] = None) -> Dict[str, float]:
        """Update all positions with current market prices.

        Returns dict of symbol -> unrealized_pnl.
        """
        # Use provided market_data or default to self.market_data
        md = market_data or self.market_data
        if md is None:
            return {}

        with self._lock:
            pnl_changes = {}

            for symbol, position in self._positions.items():
                if position.is_flat:
                    continue

                quote = md.get_price(symbol)
                if quote is None:
                    continue

                old_pnl = position.unrealized_pnl
                position.update_price(quote.last)
                pnl_changes[symbol] = position.unrealized_pnl - old_pnl

                if self.on_position_update:
                    self.on_position_update(position)

            # Update account unrealized P&L
            self.account.unrealized_pnl = sum(p.unrealized_pnl for p in self._positions.values())

            return pnl_changes

    def get_portfolio_summary(self) -> Dict[str, Any]:
        """Get complete portfolio summary."""
        with self._lock:
            self.mark_to_market()

            positions = self.get_all_positions()

            long_exposure = sum(p.market_value for p in positions.values() if p.is_long)
            short_exposure = sum(p.market_value for p in positions.values() if p.is_short)
            gross_exposure = long_exposure + short_exposure
            net_exposure = long_exposure - short_exposure

            total_market_value = gross_exposure

            return {
                "account_id": self.account.id,
                "equity": float(self.account.equity),
                "cash": float(self.account.cash_balance),
                "buying_power": float(self.account.buying_power),
                "margin_used": float(self.account.margin_used),
                "unrealized_pnl": float(self.account.unrealized_pnl),
                "realized_pnl": float(self.account.realized_pnl),
                "effective_equity": float(self.account.effective_equity),
                "total_return_pct": float(self.account.total_return_pct),
                "total_market_value": float(total_market_value),
                "gross_exposure": float(gross_exposure),
                "net_exposure": float(net_exposure),
                "long_exposure": float(long_exposure),
                "short_exposure": float(short_exposure),
                "num_positions": len(positions),
                "positions": {
                    symbol: pos.to_dict() for symbol, pos in positions.items()
                },
            }

    def get_exposure_by_sector(self) -> Dict[str, float]:
        """Get exposure grouped by sector."""
        with self._lock:
            self.mark_to_market()  # Ensure current prices
            sector_exposure = defaultdict(float)
            for symbol, position in self._positions.items():
                if position.is_flat:
                    continue
                sector = self.sector_map.get(symbol, "UNKNOWN")
                sector_exposure[sector] += float(position.market_value) * (1 if position.is_long else -1)
            return dict(sector_exposure)

    def get_exposure_by_currency(self) -> Dict[str, float]:
        """Get exposure grouped by currency."""
        with self._lock:
            self.mark_to_market()  # Ensure current prices
            currency_exposure = defaultdict(float)
            for symbol, position in self._positions.items():
                if position.is_flat:
                    continue
                currency = self.currency_map.get(symbol, "USD")
                currency_exposure[currency] += float(position.market_value) * (1 if position.is_long else -1)
            return dict(currency_exposure)

    def get_concentration(self, symbol: str) -> float:
        """Get position concentration as % of equity."""
        with self._lock:
            position = self._positions.get(symbol)
            if position is None or position.is_flat:
                return 0.0
            equity = self.account.effective_equity
            if equity <= 0:
                return 0.0
            return (position.market_value / equity) * 100

    def create_snapshot(self) -> PortfolioSnapshot:
        """Create a daily portfolio snapshot."""
        with self._lock:
            self.mark_to_market()

            positions = self.get_all_positions()

            long_exposure = sum(p.market_value for p in positions.values() if p.is_long)
            short_exposure = sum(p.market_value for p in positions.values() if p.is_short)
            gross_exposure = long_exposure + short_exposure
            net_exposure = long_exposure - short_exposure

            # Update peak equity
            if self.account.effective_equity > self.account.peak_equity:
                self.account.peak_equity = self.account.effective_equity

            # Calculate drawdown
            drawdown_pct = 0.0
            if self.account.peak_equity > 0:
                drawdown_pct = float(
                    (self.account.peak_equity - self.account.effective_equity)
                    / self.account.peak_equity
                ) * 100

            # Get exposure data
            sector_exposure = self.get_exposure_by_sector()
            currency_exposure = self.get_exposure_by_currency()
            sector_exposure_json = str(sector_exposure)  # Store as string for JSON
            currency_exposure_json = str(currency_exposure)

            snapshot = PortfolioSnapshot(
                account_id=self.account.id,
                date=date.today(),
                total_equity=float(self.account.effective_equity),
                cash_balance=float(self.account.cash_balance),
                buying_power=float(self.account.buying_power),
                margin_used=float(self.account.margin_used),
                total_unrealized_pnl=float(self.account.unrealized_pnl),
                total_realized_pnl=float(self.account.realized_pnl),
                gross_exposure=float(gross_exposure),
                net_exposure=float(net_exposure),
                long_exposure=float(long_exposure),
                short_exposure=float(short_exposure),
                num_positions=len(positions),
                sector_exposure=sector_exposure,
                currency_exposure=currency_exposure,
            )

            self._daily_snapshots.append(snapshot)
            self._last_snapshot_date = date.today()

            return snapshot

    def get_snapshots(self, limit: Optional[int] = None) -> List[PortfolioSnapshot]:
        """Get historical snapshots."""
        with self._lock:
            if limit:
                return self._daily_snapshots[-limit:]
            return list(self._daily_snapshots)

    def get_fill_history(self, symbol: Optional[str] = None, limit: Optional[int] = None) -> List[Fill]:
        """Get fill history."""
        with self._lock:
            fills = self._fill_history
            if symbol:
                fills = [f for f in fills if f.symbol == symbol]
            if limit:
                fills = fills[-limit:]
            return fills

    def apply_cash_adjustment(self, amount: float, description: str = "") -> None:
        """Apply cash adjustment (deposit/withdrawal)."""
        with self._lock:
            self.account.cash_balance += amount
            self.account.equity += amount
            self.account.buying_power += amount  # Simplified
            self.account.updated_at = datetime.now(timezone.utc)

    def calculate_buying_power(self, margin_config: Any) -> float:
        """Calculate current buying power based on margin config."""
        with self._lock:
            if not margin_config.enabled:
                return self.account.cash_balance

            # Reg T margin: 2x equity for marginable securities
            # Simplified: buying power = cash + (equity * (leverage - 1))
            max_leverage = margin_config.max_leverage
            equity = self.account.effective_equity

            if equity <= 0:
                return 0.0

            # Margin used = sum of position values * (1 - 1/leverage) for leveraged positions
            # Simplified: buying power = equity * leverage - gross_exposure
            positions = self.get_all_positions()
            gross_exposure = sum(p.market_value for p in positions.values())

            buying_power = equity * max_leverage - gross_exposure
            return max(buying_power, 0.0)

    def check_margin_call(self, margin_config: Any) -> bool:
        """Check if margin call is triggered."""
        with self._lock:
            if not margin_config.enabled:
                return False

            equity = self.account.effective_equity
            positions = self.get_all_positions()
            gross_exposure = sum(p.market_value for p in positions.values())

            if gross_exposure <= 0:
                return False

            # Maintenance margin requirement
            maintenance_req = gross_exposure * margin_config.maintenance_margin
            return equity < maintenance_req

    def get_margin_status(self, margin_config: Any) -> Dict[str, Any]:
        """Get detailed margin status."""
        with self._lock:
            equity = self.account.effective_equity
            positions = self.get_all_positions()
            gross_exposure = sum(p.market_value for p in positions.values())
            net_exposure = sum(
                p.market_value * (1 if p.is_long else -1) for p in positions.values()
            )

            maintenance_req = gross_exposure * margin_config.maintenance_margin
            initial_req = gross_exposure * margin_config.initial_margin

            return {
                "equity": equity,
                "gross_exposure": gross_exposure,
                "net_exposure": net_exposure,
                "maintenance_requirement": maintenance_req,
                "initial_requirement": initial_req,
                "margin_used": gross_exposure - equity,
                "margin_available": equity - maintenance_req,
                "margin_call": equity < maintenance_req,
                "leverage": gross_exposure / equity if equity > 0 else 0,
            }


def create_portfolio_manager(
    config: Optional[PaperTradingConfig] = None,
    market_data: Optional[MarketDataProvider] = None,
    account: Optional[Account] = None,
    sector_map: Optional[Dict[str, str]] = None,
    currency_map: Optional[Dict[str, str]] = None,
) -> PortfolioManager:
    """Factory function to create portfolio manager."""
    return PortfolioManager(config, market_data, account, sector_map, currency_map)