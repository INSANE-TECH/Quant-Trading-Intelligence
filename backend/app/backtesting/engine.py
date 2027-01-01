"""Day 6: Backtesting Engine - main orchestrator."""

from __future__ import annotations

import uuid
from datetime import datetime, date
from typing import List, Dict, Any, Optional

from app.backtesting.config import BacktestConfig, DEFAULT_BACKTEST_CONFIG
from app.backtesting.models import (
    Trade, TradeDirection, TradeStatus, EquityPoint, BacktestResult,
)
from app.backtesting.execution import simulate_market_order, check_stop_take_profit
from app.strategy.config import DEFAULT_STRATEGY_CONFIG, StrategyConfig
from app.strategy.engine import StrategyEngine
from app.strategy.models import DecisionType


class BacktestEngine:
    def __init__(
        self,
        config: Optional[BacktestConfig] = None,
        strategy_config: Optional[StrategyConfig] = None,
    ):
        self.config = config or DEFAULT_BACKTEST_CONFIG
        self.strategy_config = strategy_config or DEFAULT_STRATEGY_CONFIG
        self.strategy_engine = StrategyEngine(self.strategy_config)
        # adapt strategy config db_path
        self.strategy_engine.config.db_path = self.config.db_path

    def run(
        self,
        instrument_id: int,
        symbol: str,
        exchange: str,
        candles: List[Dict[str, Any]],
        ml_predictions: Optional[Dict[int, Any]] = None,
    ) -> BacktestResult:
        candles = sorted(candles, key=lambda c: c["trading_date"])
        if not candles:
            raise ValueError("no candles")
        start_date = self._to_date(candles[0]["trading_date"])
        end_date = self._to_date(candles[-1]["trading_date"])

        cash = self.config.initial_equity
        positions: Dict[str, Dict[str, Any]] = {}  # symbol -> position dict
        trades: List[Trade] = []
        equity_curve: List[EquityPoint] = []
        total_commission = 0.0
        total_slippage = 0.0
        peak_equity = self.config.initial_equity
        max_drawdown = 0.0

        # Pending decision from previous bar: signal at candle i must not execute
        # on candle i; earliest execution is candle i+1.
        pending_decision = None  # Decision or None

        for i, bar in enumerate(candles):
            # execute pending decision from previous bar (signal at i-1 executes at i)
            if pending_decision is not None:
                dec = pending_decision
                sym = symbol
                has_pos = sym in positions

                if dec.decision == DecisionType.BUY and not has_pos:
                    plan = dec.trade_plan
                    if plan is not None:
                        qty = dec.position_size.quantity if dec.position_size else 0.0
                        if qty and qty > 0:
                            from app.backtesting.models import Order, OrderSide, OrderType
                            order = Order(
                                order_id=str(uuid.uuid4()),
                                symbol=symbol,
                                side=OrderSide.BUY,
                                order_type=OrderType.MARKET,
                                quantity=qty,
                            )
                            fill = simulate_market_order(order, bar, self.config)
                            if fill is not None:
                                cost = fill.price * fill.quantity + fill.commission
                                if cost <= cash:
                                    cash -= cost
                                    total_commission += fill.commission
                                    total_slippage += fill.slippage
                                    positions[symbol] = {
                                        "direction": "LONG",
                                        "quantity": fill.quantity,
                                        "entry_price": fill.price,
                                        "entry_time": fill.timestamp,
                                        "entry_commission": fill.commission,
                                        "stop_loss": plan.stop_loss,
                                        "take_profit": plan.take_profit,
                                    }
                elif dec.decision == DecisionType.SELL and has_pos and positions[sym]["direction"] == "LONG":
                    # close long via market order
                    pos = positions[sym]
                    from app.backtesting.models import Order, OrderSide, OrderType
                    order = Order(order_id=str(uuid.uuid4()), symbol=symbol, side=OrderSide.SELL,
                                  order_type=OrderType.MARKET, quantity=pos["quantity"])
                    fill = simulate_market_order(order, bar, self.config)
                    if fill is not None:
                        qty = fill.quantity
                        pnl = (fill.price - pos["entry_price"]) * qty - fill.commission
                        cash += fill.price * qty - fill.commission
                        total_commission += fill.commission
                        total_slippage += fill.slippage
                        trade = Trade(
                            trade_id=str(uuid.uuid4()),
                            symbol=symbol,
                            direction=TradeDirection.LONG,
                            quantity=qty,
                            entry_price=pos["entry_price"],
                            entry_time=pos["entry_time"],
                            exit_price=fill.price,
                            exit_time=fill.timestamp,
                            exit_reason="signal",
                            pnl=pnl,
                            commission=fill.commission,
                            slippage=fill.slippage,
                            status=TradeStatus.CLOSED,
                        )
                        trades.append(trade)
                        del positions[sym]
                elif dec.decision == DecisionType.SELL and self.config.allow_short and not has_pos:
                    plan = dec.trade_plan
                    if plan is not None:
                        qty = dec.position_size.quantity if dec.position_size else 0.0
                        if qty and qty > 0:
                            from app.backtesting.models import Order, OrderSide, OrderType
                            order = Order(
                                order_id=str(uuid.uuid4()),
                                symbol=symbol,
                                side=OrderSide.SELL,
                                order_type=OrderType.MARKET,
                                quantity=qty,
                            )
                            fill = simulate_market_order(order, bar, self.config)
                            if fill is not None:
                                proceeds = fill.price * fill.quantity - fill.commission
                                cash += proceeds
                                total_commission += fill.commission
                                total_slippage += fill.slippage
                                positions[symbol] = {
                                    "direction": "SHORT",
                                    "quantity": fill.quantity,
                                    "entry_price": fill.price,
                                    "entry_time": fill.timestamp,
                                    "entry_commission": fill.commission,
                                    "stop_loss": plan.stop_loss,
                                    "take_profit": plan.take_profit,
                                }

                pending_decision = None

            # process exits first (stop-loss / take-profit) - these execute on same bar as trigger
            for sym, pos in list(positions.items()):
                trigger = check_stop_take_profit(
                    pos["direction"], bar, pos["stop_loss"], pos["take_profit"]
                )
                if trigger:
                    exit_price = pos["stop_loss"] if trigger == "stop" else pos["take_profit"]
                    # apply slippage
                    if pos["direction"] == "LONG":
                        exit_fill = exit_price * (1 - self.config.slippage_pct)
                    else:
                        exit_fill = exit_price * (1 + self.config.slippage_pct)
                    qty = pos["quantity"]
                    if pos["direction"] == "LONG":
                        pnl = (exit_fill - pos["entry_price"]) * qty
                    else:
                        pnl = (pos["entry_price"] - exit_fill) * qty
                    commission = exit_fill * qty * self.config.commission_rate
                    # Include entry commission in trade P&L for accurate accounting
                    entry_commission = pos.get("entry_commission", 0.0)
                    total_trade_commission = commission + entry_commission
                    pnl -= total_trade_commission
                    total_commission += commission
                    total_slippage += abs(exit_fill - exit_price) * qty
                    trade = Trade(
                        trade_id=str(uuid.uuid4()),
                        symbol=sym,
                        direction=TradeDirection.LONG if pos["direction"] == "LONG" else TradeDirection.SHORT,
                        quantity=qty,
                        entry_price=pos["entry_price"],
                        entry_time=pos["entry_time"],
                        exit_price=exit_fill,
                        exit_time=self._to_datetime(bar["trading_date"]),
                        exit_reason=trigger,
                        pnl=pnl,
                        commission=total_trade_commission,
                        slippage=abs(exit_fill - exit_price) * qty,
                        status=TradeStatus.CLOSED,
                    )
                    trades.append(trade)
                    # Correct cash adjustment:
                    # LONG: receive exit proceeds (exit_fill * qty - commission)
                    # SHORT: pay cover cost (exit_fill * qty + commission)
                    if pos["direction"] == "LONG":
                        cash += exit_fill * qty - commission
                    else:
                        cash -= exit_fill * qty + commission
                    del positions[sym]

            # generate decision using history up to i (no future data)
            history = candles[: i + 1]
            # ML prediction (if provided) must be indexed by bar position and
            # computed only from data available up to that bar (caller responsibility).
            ml_pred = None
            if ml_predictions is not None:
                ml_pred = ml_predictions.get(i) if isinstance(ml_predictions, dict) else None
            decision = self.strategy_engine.generate_decision(
                instrument_id=instrument_id,
                symbol=symbol,
                exchange=exchange,
                candles=[self._bar_to_candle(b) for b in history],
                ml_prediction=ml_pred,
                decision_date=self._to_datetime(bar["trading_date"]),
            )
            # Store decision for next bar execution
            if decision.decision in (DecisionType.BUY, DecisionType.SELL):
                pending_decision = decision

            # equity
            positions_value = 0.0
            for sym, pos in positions.items():
                if pos["direction"] == "LONG":
                    positions_value += float(bar["close"]) * pos["quantity"]
                else:
                    # Short MTM: liability-based accounting.
                    # Cash already holds short-sale proceeds at entry.
                    # Short position is a liability: we owe the shares at current market price.
                    # Equity = cash - (close * qty) for short.
                    # But since we track positions_value as an adjustment to cash,
                    # positions_value should be negative of the liability.
                    # So: positions_value -= close * qty
                    positions_value -= float(bar["close"]) * pos["quantity"]
            equity = cash + positions_value
            if equity > peak_equity:
                peak_equity = equity
            dd = (peak_equity - equity) / peak_equity if peak_equity > 0 else 0.0
            if dd > max_drawdown:
                max_drawdown = dd
            equity_curve.append(EquityPoint(
                timestamp=self._to_datetime(bar["trading_date"]),
                cash=cash,
                equity=equity,
                positions_value=positions_value,
                drawdown=dd,
            ))

        # close remaining positions at last close
        last_close = float(candles[-1]["close"])
        for sym, pos in list(positions.items()):
            if pos["direction"] == "LONG":
                pnl = (last_close - pos["entry_price"]) * pos["quantity"]
            else:
                pnl = (pos["entry_price"] - last_close) * pos["quantity"]
            commission = last_close * pos["quantity"] * self.config.commission_rate
            # Include entry commission in trade P&L for accurate accounting
            entry_commission = pos.get("entry_commission", 0.0)
            total_trade_commission = commission + entry_commission
            pnl -= total_trade_commission
            total_commission += commission
            trade = Trade(
                trade_id=str(uuid.uuid4()),
                symbol=sym,
                direction=TradeDirection.LONG if pos["direction"] == "LONG" else TradeDirection.SHORT,
                quantity=pos["quantity"],
                entry_price=pos["entry_price"],
                entry_time=pos["entry_time"],
                exit_price=last_close,
                exit_time=self._to_datetime(candles[-1]["trading_date"]),
                exit_reason="end_of_backtest",
                pnl=pnl,
                commission=total_trade_commission,
                slippage=0.0,
                status=TradeStatus.CLOSED,
            )
            trades.append(trade)
            if pos["direction"] == "LONG":
                cash += last_close * pos["quantity"] - commission
            else:
                cash -= last_close * pos["quantity"] + commission
            del positions[sym]

        final_equity = cash
        total_return = (final_equity - self.config.initial_equity) / self.config.initial_equity
        winning = sum(1 for t in trades if t.pnl > 0)
        losing = sum(1 for t in trades if t.pnl <= 0)
        win_rate = winning / len(trades) if trades else 0.0
        gross_profit = sum(t.pnl for t in trades if t.pnl > 0)
        gross_loss = abs(sum(t.pnl for t in trades if t.pnl < 0))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
        # Sharpe / Sortino from per-bar equity returns
        import numpy as _np
        eq_vals = [e.equity for e in equity_curve]
        returns = _np.diff(eq_vals) / _np.array(eq_vals[:-1]) if len(eq_vals) > 1 else _np.array([])
        rf_per_bar = (1 + self.config.risk_free_rate) ** (1.0 / 252.0) - 1.0 if self.config.risk_free_rate else 0.0
        excess = returns - rf_per_bar
        sharpe = None
        sortino = None
        if returns.size >= 2 and _np.std(returns, ddof=1) > 0:
            sharpe = float(_np.mean(excess) / _np.std(returns, ddof=1) * _np.sqrt(252))
        downside = returns[returns < 0]
        if downside.size >= 2 and _np.std(downside, ddof=1) > 0:
            sortino = float(_np.mean(excess) / _np.std(downside, ddof=1) * _np.sqrt(252))
        # Calmar = annualized return / max drawdown.
        # Annualization counts elapsed trading intervals (len(eq_vals) - 1 bars), so the
        # initial equity point is excluded from the year count. Equity curve includes the
        # initial bar, so n_years = (n_points - 1) / 252.
        calmar = None
        if max_drawdown > 0 and len(eq_vals) > 1:
            total_ret = (eq_vals[-1] / eq_vals[0]) - 1.0
            n_years = (len(eq_vals) - 1) / 252.0
            if n_years > 0:
                ann_ret = (1 + total_ret) ** (1.0 / n_years) - 1.0
                calmar = float(ann_ret / max_drawdown)
        # benchmark
        first_close = float(candles[0]["close"])
        last_c = float(candles[-1]["close"])
        benchmark_return = (last_c / first_close) - 1.0 if first_close > 0 else 0.0
        benchmark_equity = self.config.initial_equity * (1 + benchmark_return)

        result = BacktestResult(
            backtest_id=str(uuid.uuid4()),
            start_date=start_date,
            end_date=end_date,
            initial_equity=self.config.initial_equity,
            final_equity=final_equity,
            total_return=total_return,
            total_trades=len(trades),
            winning_trades=winning,
            losing_trades=losing,
            win_rate=win_rate,
            profit_factor=profit_factor,
            max_drawdown=max_drawdown,
            total_commission=total_commission,
            total_slippage=total_slippage,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            calmar_ratio=calmar,
            trades=trades,
            equity_curve=equity_curve,
            benchmark_return=benchmark_return,
            benchmark_equity=benchmark_equity,
        )
        return result

    def _to_date(self, v):
        if isinstance(v, date):
            return v
        if isinstance(v, datetime):
            return v.date()
        return date.fromisoformat(str(v)[:10])

    def _to_datetime(self, v):
        if isinstance(v, datetime):
            return v
        if isinstance(v, date):
            return datetime.combine(v, datetime.min.time())
        return datetime.fromisoformat(str(v)[:19])

    def _bar_to_candle(self, b):
        return {
            "open": b["open"],
            "high": b["high"],
            "low": b["low"],
            "close": b["close"],
            "volume": b["volume"],
            "trading_date": b["trading_date"],
        }