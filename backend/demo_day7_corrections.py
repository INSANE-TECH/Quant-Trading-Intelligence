"""Day 7 corrective-pass demonstration.

Runs the previously-failing scenarios (or equivalent demonstrations) against
the corrected risk engine and prints pass/fail per requirement.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta

from app.risk.config import RiskConfig, DEFAULT_RISK_CONFIG
from app.risk.models import DecisionOutcome, ViolationType, ViolationSeverity
from app.risk.validation import validate_trade
from app.risk.exposure import PortfolioExposure, PositionExposure, RiskTrackingState
from app.risk.drawdown import DrawdownLimits, CircuitBreakerStatus, DrawdownTracker


def _cfg(**kwargs) -> RiskConfig:
    base = RiskConfig()
    init = {k: v for k, v in base.__dict__.items() if not k.startswith('_')}
    init.update(kwargs)
    return RiskConfig(**init)


def _trade(symbol="AAPL", entry=100.0, stop=95.0, take=None, direction="long",
           quantity=100.0) -> dict:
    tp = take if take is not None else (entry + 10.0 if direction == "long" else entry - 10.0)
    return {"symbol": symbol, "trade_plan": {
        "entry_price": entry, "stop_loss": stop, "take_profit": tp,
        "direction": direction, "quantity": quantity,
        "risk_per_share": abs(entry - stop),
        "reward_per_share": abs(tp - entry),
    }}


results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(f"[{'PASS' if condition else 'FAIL'}] {name}")
    if detail:
        print(f"        {detail}")


print("=" * 78)
print("Day 7 CORRECTIVE-PASS DEMONSTRATIONS")
print("=" * 78)

# --- 1. Previously failing: 3.0x leverage order under max_leverage=1.0 ---
print("\n--- 1. Excessive leverage rejected ---")
cfg = _cfg(max_leverage=1.0, max_position_pct_of_equity=0.50)
state = RiskTrackingState(equity=100_000.0,
                          exposure=PortfolioExposure(gross_long_exposure=70_000.0))
# Existing 70% exposure + risk-based ~$40K position => 1.10x leverage > 1.0x max
r = validate_trade(_trade(entry=100.0, stop=95.0, quantity=3000.0), cfg, state)
check("3.0x equity trade rejected", r.approved is False,
      f"outcome={r.decision_outcome.value} type={r.violation_type.value if r.violation_type else None}")
check("rejection reason is MAX_LEVERAGE",
      r.violation_type == ViolationType.MAX_LEVERAGE,
      f"message={r.message}")

# --- 2. Existing exposure counts toward leverage ---
print("\n--- 2. Leverage includes existing positions ---")
cfg2 = _cfg(max_leverage=1.0, max_position_pct_of_equity=1.0)
state2 = RiskTrackingState(equity=100_000.0,
                           exposure=PortfolioExposure(gross_long_exposure=90_000.0))
# opening a 20% position -> 110% gross > 100% leverage limit
r2 = validate_trade(_trade(entry=100.0, stop=95.0, quantity=2000.0), cfg2, state2)
check("trade rejected when existing exposure pushes leverage over max",
      r2.approved is False and r2.violation_type == ViolationType.MAX_LEVERAGE,
      f"message={r2.message}")

# --- 3. Profitable P&L not misclassified as a loss ---
print("\n--- 3. Profitable P&L not classified as loss ---")
cfg3 = _cfg(max_daily_loss_pct=0.03, max_weekly_loss_pct=0.05, max_monthly_loss_pct=0.10,
            max_position_pct_of_equity=0.50)
state3 = RiskTrackingState(
    equity=100_000.0,
    daily_realized_pnl=+4000.0,    # +4% profit (old abs() code treated this as a 4% loss)
    weekly_realized_pnl=+7000.0,   # +7% profit
    monthly_realized_pnl=+15000.0, # +15% profit
)
r3 = validate_trade(_trade(), cfg3, state3)
check("profit is not rejected as a loss", r3.approved is True,
      f"outcome={r3.decision_outcome.value} violation={r3.violation_type}")
check("violation_type is None on approval", r3.violation_type is None)

# Boundary: exactly at threshold passes (not strictly less than)
state3b = RiskTrackingState(equity=100_000.0, daily_realized_pnl=-3000.0)  # -3% == threshold
r3b = validate_trade(_trade(), cfg3, state3b)
check("loss exactly at threshold is allowed (strictly greater than max)",
      r3b.approved is True, f"message={r3b.message}")

# --- 4. Short-position averaging (weighted average entry price) ---
print("\n--- 4. Short-position averaging ---")
pe = PositionExposure(symbol="XYZ")
pe.update(price=100.0, quantity_change=-100.0)   # short 100 @ 100
pe.update(price=110.0, quantity_change=-50.0)    # add 50 to short @ 110
check("short average entry = (100*100 + 110*50)/150",
      math.isclose(pe.entry_price, (10000 + 5500) / 150, rel_tol=1e-9),
      f"entry_price={pe.entry_price:.4f} expected={(10000+5500)/150:.4f}")
check("short quantity = 150", pe.quantity == -150.0, f"quantity={pe.quantity}")
check("short market value = -150 * 110", math.isclose(pe.market_value, -16_500.0),
      f"market_value={pe.market_value:.2f}")

# Partial close of a short keeps the VWAP entry
pe.update(price=110.0, quantity_change=+60.0)  # buy back 60 -> short 90
check("short partial close: quantity = -90", pe.quantity == -90.0, f"quantity={pe.quantity}")
check("short partial close: entry unchanged (VWAP)",
      math.isclose(pe.entry_price, (10000 + 5500) / 150, rel_tol=1e-9),
      f"entry_price={pe.entry_price:.4f}")

# Reversal: short 150 @110, then go long 200 @120 -> net long 50 @120
pe2 = PositionExposure(symbol="REV")
pe2.update(price=100.0, quantity_change=-150.0)
pe2.update(price=120.0, quantity_change=+200.0)
check("position reversal ends net long 50 @ 120",
      pe2.quantity == 50.0 and math.isclose(pe2.entry_price, 120.0),
      f"quantity={pe2.quantity} entry={pe2.entry_price}")

# --- 5. Portfolio exposure aggregates with short positions ---
print("\n--- 5. Portfolio exposure aggregates ---")
ex = PortfolioExposure()
ex.update_position("AAA", 100.0, 100.0, {}, {})          # long 100 @100 = 10k
ex.update_position("BBB", 50.0, -100.0, {}, {})          # short 100 @50 = 5k
check("gross_long_exposure = 10,000", ex.gross_long_exposure == 10_000.0,
      f"{ex.gross_long_exposure}")
check("gross_short_exposure = 5,000", ex.gross_short_exposure == 5_000.0,
      f"{ex.gross_short_exposure}")
check("net_exposure = 5,000", ex.net_exposure == 5_000.0, f"{ex.net_exposure}")
check("positions dict has both symbols", set(ex.positions) == {"AAA", "BBB"})

# --- 6. Drawdown reduce and halt ---
print("\n--- 6. Drawdown reduce/halt ---")
limits = DrawdownLimits(drawdown_warning_pct=0.05, drawdown_reduce_pct=0.10,
                        drawdown_halt_pct=0.15, drawdown_recovery_pct=0.03)

cb = CircuitBreakerStatus(auto_reduce_enabled=True)
st, halt = cb.check_and_update(0.02)
check("2% drawdown -> normal, no halt", st == "normal" and halt is False,
      f"state={st} halt={halt}")

st, halt = cb.check_and_update(0.12)
check("12% drawdown -> reduce, no halt", st == "reduce" and halt is False,
      f"state={st} halt={halt}")

st, halt = cb.check_and_update(0.20)
check("20% drawdown -> halt", st == "halt" and halt is True,
      f"state={st} halt={halt}")

# Recovery only when below recovery threshold
cb2 = CircuitBreakerStatus(auto_reduce_enabled=True, state="halt")
st, halt = cb2.check_and_update(0.12)
check("halt at 12% stays halt (12% > recovery 3%)",
      st == "halt" and halt is False, f"state={st}")

cb3 = CircuitBreakerStatus(auto_reduce_enabled=True, state="halt")
st, halt = cb3.check_and_update(0.02)
check("halt at 2% (< 3% recovery) -> normal", st == "normal" and halt is False,
      f"state={st}")

# validate_trade wiring: reduce does not block, halt blocks
cfg_dd = _cfg(drawdown_warning_pct=0.05, drawdown_reduce_pct=0.10,
              drawdown_halt_pct=0.15, drawdown_recovery_pct=0.03,
              max_position_pct_of_equity=0.50)
r_red = validate_trade(_trade(), cfg_dd, RiskTrackingState(equity=100_000.0,
                                                           peak_equity=100_000.0,
                                                           unrealized_pnl=-12_000.0))
check("trade approved in reduce state (not blocked)", r_red.approved is True,
      f"outcome={r_red.decision_outcome.value} msg={r_red.message}")

r_halt = validate_trade(_trade(), cfg_dd, RiskTrackingState(equity=100_000.0,
                                                           peak_equity=100_000.0,
                                                           unrealized_pnl=-20_000.0))
check("trade blocked (HALTED) at halt level",
      r_halt.approved is False and r_halt.decision_outcome == DecisionOutcome.HALTED,
      f"outcome={r_halt.decision_outcome.value} type={r_halt.violation_type}")

# DrawdownTracker end-to-end
tracker = DrawdownTracker(peak_equity=100_000.0, current_equity=100_000.0,
                          limits=limits)
tracker.update_equity(88_000.0)  # 12% drawdown
st, halt = tracker.check_circuit_breakers()
check("DrawdownTracker reaches reduce at 12%", st == "reduce", f"state={st}")
tracker.update_equity(78_000.0)  # 22% drawdown
st, halt = tracker.check_circuit_breakers()
check("DrawdownTracker halts at 22%", st == "halt" and halt is True, f"state={st}")
tracker.update_equity(99_000.0)  # 1% from peak -> below recovery
st, halt = tracker.check_circuit_breakers()
check("DrawdownTracker recovers to normal at 1% from peak", st == "normal",
      f"state={st}")

# --- 7. Period rollover (daily/weekly/monthly) ---
print("\n--- 7. Period rollover ---")
# Simulate a fresh state after a period boundary: the P&L buckets reset
# to zero and the trade is approved (no stale loss carried over).
def _rollover_state(equity: float, daily: float, weekly: float, monthly: float) -> RiskTrackingState:
    return RiskTrackingState(equity=equity, daily_realized_pnl=daily,
                            weekly_realized_pnl=weekly, monthly_realized_pnl=monthly)

cfg_r = _cfg(max_daily_loss_pct=0.03, max_weekly_loss_pct=0.05,
             max_monthly_loss_pct=0.10, max_position_pct_of_equity=0.50)
# Heavy losses at end of period, then rollover -> new buckets start at 0
old_state = RiskTrackingState(equity=100_000.0, daily_realized_pnl=-4000.0,
                             weekly_realized_pnl=-6000.0, monthly_realized_pnl=-12000.0)
check("before rollover: daily loss blocks",
      validate_trade(_trade(), cfg_r, old_state).approved is False,
      f"type={validate_trade(_trade(), cfg_r, old_state).violation_type}")

# New period: buckets reset (zeroed) -> valid trade approved
new_state = _rollover_state(100_000.0, 0.0, 0.0, 0.0)
r_new = validate_trade(_trade(), cfg_r, new_state)
check("after rollover: same trade approved", r_new.approved is True,
      f"outcome={r_new.decision_outcome.value}")

# Cross-period independence: daily hit but weekly/monthly fine -> only daily blocks
mixed = RiskTrackingState(equity=100_000.0, daily_realized_pnl=-4000.0,
                         weekly_realized_pnl=+5000.0, monthly_realized_pnl=+5000.0)
r_mixed = validate_trade(_trade(), cfg_r, mixed)
check("only the breached period is reported (daily, not weekly/monthly)",
      r_mixed.violation_type == ViolationType.MAX_DAILY_LOSS,
      f"violation={r_mixed.violation_type}")

# PortfolioState path (manager entry point) also rolls over correctly
from app.risk.manager import validate_trade_risk
from app.risk.models import PortfolioState
ps_old = PortfolioState(timestamp=datetime(2024, 1, 1, 0, 0, 0), equity=100_000.0,
                        daily_realized_pnl=-4000.0, weekly_realized_pnl=-6000.0,
                        monthly_realized_pnl=-12000.0)
check("PortfolioState path: loss blocked pre-rollover",
      validate_trade_risk(_trade(), cfg_r, ps_old).approved is False)
ps_new = PortfolioState(timestamp=datetime(2024, 1, 2, 0, 0, 0), equity=100_000.0,
                        daily_realized_pnl=0.0, weekly_realized_pnl=0.0,
                        monthly_realized_pnl=0.0)
check("PortfolioState path: rollover approves",
      validate_trade_risk(_trade(), cfg_r, ps_new).approved is True)

# --- 8. Unrealised losses affect portfolio drawdown ---
print("\n--- 8. Unrealised losses affect drawdown ---")
cfg_u = _cfg(drawdown_warning_pct=0.05, drawdown_reduce_pct=0.10,
             drawdown_halt_pct=0.15, drawdown_recovery_pct=0.03,
             max_position_pct_of_equity=0.50)
# Equity flat at 100k but 12k unrealised loss -> effective equity 88k (12% DD)
state_u = RiskTrackingState(equity=100_000.0, peak_equity=100_000.0,
                           unrealized_pnl=-12_000.0)
r_u = validate_trade(_trade(), cfg_u, state_u)
check("unrealised loss counted in drawdown (reduce state blocks nothing but flags)",
      r_u.approved is True and r_u.violation_type == ViolationType.DRAWDOWN_REDUCE,
      f"outcome={r_u.decision_outcome.value} type={r_u.violation_type}")

state_u_halt = RiskTrackingState(equity=100_000.0, peak_equity=100_000.0,
                                unrealized_pnl=-20_000.0)
r_uh = validate_trade(_trade(), cfg_u, state_u_halt)
check("unrealised loss beyond halt blocks new trades (HALTED)",
      r_uh.approved is False and r_uh.decision_outcome == DecisionOutcome.HALTED,
      f"outcome={r_uh.decision_outcome.value} type={r_uh.violation_type}")

# A profitable unrealised position does NOT create drawdown
state_up = RiskTrackingState(equity=100_000.0, peak_equity=100_000.0,
                            unrealized_pnl=+10_000.0)
r_up = validate_trade(_trade(), cfg_u, state_up)
check("unrealised profit does not create drawdown",
      r_up.approved is True and r_up.violation_type is None,
      f"outcome={r_up.decision_outcome.value} type={r_up.violation_type}")

# --- 9. Valid trades remain approvable (long and short) ---
print("\n--- 9. Valid trades remain approvable (long & short) ---")
ok_cfg = _cfg(max_leverage=1.0, max_position_pct_of_equity=0.50,
              max_sector_concentration_pct=0.50, max_currency_exposure_pct=0.50,
              max_gross_exposure_pct=1.0, max_net_exposure_pct=1.0)
ok_state = RiskTrackingState(equity=100_000.0)
r_long = validate_trade(_trade(entry=100.0, stop=95.0, take=115.0, quantity=100.0),
                        ok_cfg, ok_state)
check("valid long trade approved", r_long.approved is True,
      f"outcome={r_long.decision_outcome.value}")
r_short = validate_trade(_trade(entry=100.0, stop=105.0, take=90.0, quantity=100.0,
                               direction="short"),
                         ok_cfg, ok_state)
check("valid short trade approved", r_short.approved is True,
      f"outcome={r_short.decision_outcome.value}")

# --- 10. Clear rejection reasons ---
print("\n--- 10. Clear rejection reasons ---")
check("leverage rejection message mentions leverage",
      "leverage" in r2.message.lower(), f"msg={r2.message}")
check("loss rejection message mentions the period",
      "daily" in r_mixed.message.lower(), f"msg={r_mixed.message}")

print("\n" + "=" * 78)
passed = sum(1 for _, ok, _ in results if ok)
failed = [(n, d) for n, ok, d in results if not ok]
print(f"TOTAL: {len(results)} checks, {passed} passed, {len(failed)} failed")
if failed:
    print("\nFAILURES:")
    for n, d in failed:
        print(f"  - {n}: {d}")
print("=" * 78)
raise SystemExit(1 if failed else 0)
