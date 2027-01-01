"""Day 5: Position sizing for the Strategy Engine.

Risk-based sizing: risk_amount = equity * risk_per_trade_pct;
position_size = risk_amount / abs(entry - stop). Respects min qty, step,
fractional rules, max position pct of equity, and prevents
zero/negative/infinite sizes.
"""

from __future__ import annotations

from typing import Optional, Tuple

import math

from app.strategy.config import StrategyConfig
from app.strategy.models import PositionSize
from app.strategy.validation import validate_position_size


def compute_position_size(
    entry_price: float,
    stop_loss: float,
    equity: Optional[float] = None,
    config: Optional[StrategyConfig] = None,
) -> PositionSize:
    """Compute a position size. Returns PositionSize with valid=False on failure."""
    cfg = config or StrategyConfig()
    eq = equity if equity is not None else cfg.default_equity
    try:
        entry = float(entry_price)
        stop = float(stop_loss)
        eqf = float(eq)
    except (TypeError, ValueError):
        return PositionSize(
            quantity=0.0, risk_amount=0.0,
            equity_used=0.0, position_value=0.0, qty_before_constraints=0.0,
            valid=False, invalid_reason="non-numeric input",
        )
    risk_per_share = abs(entry - stop)
    if risk_per_share <= 0 or not math.isfinite(risk_per_share):
        return PositionSize(
            quantity=0.0, risk_amount=0.0,
            equity_used=eqf, position_value=0.0, qty_before_constraints=0.0,
            valid=False, invalid_reason="zero or invalid risk per share",
        )
    if eqf <= 0 or not math.isfinite(eqf):
        return PositionSize(
            quantity=0.0, risk_amount=0.0,
            equity_used=eqf, position_value=0.0, qty_before_constraints=0.0,
            valid=False, invalid_reason="invalid equity",
        )
    risk_amount = eqf * cfg.risk_per_trade_pct
    raw_qty = risk_amount / risk_per_share
    # step rounding down
    if cfg.qty_step and cfg.qty_step > 0:
        stepped = math.floor(raw_qty / cfg.qty_step) * cfg.qty_step
    else:
        stepped = raw_qty
    if stepped < cfg.min_position_qty:
        stepped = 0.0
    if not cfg.allow_fractional_qty:
        stepped = float(int(stepped))
    # cap by max position pct of equity
    max_notional = eqf * cfg.max_position_pct_of_equity
    if stepped * entry > max_notional and entry > 0:
        stepped = max_notional / entry
        if cfg.qty_step and cfg.qty_step > 0:
            stepped = math.floor(stepped / cfg.qty_step) * cfg.qty_step
        if stepped < cfg.min_position_qty:
            stepped = 0.0
    if stepped <= 0 or not math.isfinite(stepped):
        return PositionSize(
            quantity=0.0, risk_amount=risk_amount,
            equity_used=eqf, position_value=0.0, qty_before_constraints=0.0,
            valid=False, invalid_reason="computed quantity below minimum",
        )
    notional = stepped * entry
    ok, msg = validate_position_size(stepped, entry, eqf, cfg)
    if not ok:
        return PositionSize(
            quantity=stepped, risk_amount=risk_amount,
            equity_used=eqf, position_value=notional, qty_before_constraints=raw_qty,
            valid=False, invalid_reason=msg,
        )
    return PositionSize(
        quantity=stepped, risk_amount=risk_amount,
        equity_used=eqf, position_value=notional, qty_before_constraints=raw_qty,
        valid=True, invalid_reason=None,
    )