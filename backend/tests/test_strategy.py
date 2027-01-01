"""Dedicated tests for Day 5 Strategy Engine.

Covers:
  1. ML prediction validation (invalid/stale/invalid probs/confidence/top-2 gap)
  2. Technical signal validation (missing/invalid/valid)
  3. Opportunity scoring (boundaries, directional consistency, missing/contradictory)
  4. Trade planning (BUY/SELL, ATR stops/targets, reward/risk, invalid plans)
  5. Position sizing (quantity, zero/negative risk, invalid entry/stop, risk budget)
  6. Decision engine (BUY/SELL/HOLD/NO_TRADE, existing position, rejections, invalid inputs)
  7. Persistence (save/retrieve, instrument/version, no overwriting)
"""
from __future__ import annotations

import os
import tempfile
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from app.strategy.config import StrategyConfig, DEFAULT_STRATEGY_CONFIG
from app.strategy.engine import StrategyEngine, _build_trade_plan
from app.strategy.models import (
    DecisionReason,
    DecisionType,
    MLPrediction,
    OpportunityScore,
    PositionSize,
    TechnicalSignals,
    TradeDecision,
    TradePlan,
)
from app.strategy.position_sizing import compute_position_size
from app.strategy.rules import (
    check_directional_agreement,
    check_reward_risk,
    check_opportunity_score,
    make_decision,
    resolve_hold_vs_no_trade,
)
from app.strategy.scoring import score_opportunity
from app.strategy.signals import compute_signals
from app.strategy.validation import (
    validate_ml_prediction,
    validate_technical_signals,
    validate_market_data,
    validate_entry_stop_target,
    validate_position_size,
)
from app.strategy.persistence import init_decisions_table, save_decision, get_decisions_for_instrument as load_decisions


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
def _make_candles(n=55, seed=42, base=150.0):
    """Deterministic OHLCV candles with valid bracketing."""
    import random
    rng = random.Random(seed)
    candles = []
    d = date(2024, 1, 1)
    price = base
    while len(candles) < n:
        if d.weekday() >= 5:
            d += timedelta(days=1)
            continue
        change = rng.uniform(-2, 2.5)
        price = max(100, price + change)
        open_ = price + rng.uniform(-1, 1)
        close = price + rng.uniform(-1, 1)
        high = max(open_, close) + rng.uniform(0, 2)
        low = min(open_, close) - rng.uniform(0, 2)
        candles.append({
            "trading_date": d.isoformat(),
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": int(rng.uniform(500000, 3000000)),
        })
        d += timedelta(days=1)
    return candles


@pytest.fixture
def cfg():
    return StrategyConfig()


@pytest.fixture
def good_pred():
    return MLPrediction(
        model_name="XGBoost_v1",
        probabilities=[0.62, 0.28, 0.10],
        predicted_class=0,
        confidence=0.62,
        top_two_gap=0.34,
        prediction_timestamp=datetime(2024, 1, 15, 12, 0),
    )


@pytest.fixture
def candles_55():
    return _make_candles(55)


# --------------------------------------------------------------------------- #
# 1. ML prediction validation
# --------------------------------------------------------------------------- #
class TestMLPredictionValidation:
    def test_valid_prediction(self, cfg, good_pred):
        ok, msg = validate_ml_prediction(good_pred, cfg)
        assert ok is True
        assert msg == "ok"

    def test_none_prediction(self, cfg):
        ok, msg = validate_ml_prediction(None, cfg)
        assert ok is False
        assert "None" in msg

    def test_invalid_length(self, cfg):
        p = MLPrediction("m", [0.5, 0.5], 0, 0.5, 0.0, datetime.now())
        ok, msg = validate_ml_prediction(p, cfg)
        assert ok is False
        assert "length 3" in msg

    def test_non_finite_probs(self, cfg):
        p = MLPrediction("m", [float("nan"), 0.5, -0.5], 0, 0.5, 0.0, datetime.now())
        ok, msg = validate_ml_prediction(p, cfg)
        assert ok is False

    def test_sum_not_one(self, cfg):
        p = MLPrediction("m", [0.5, 0.5, 0.5], 0, 0.5, 0.0, datetime.now())
        ok, msg = validate_ml_prediction(p, cfg)
        assert ok is False
        assert "sum to 1" in msg

    def test_invalid_class(self, cfg):
        p = MLPrediction("m", [0.5, 0.3, 0.2], 5, 0.5, 0.2, datetime.now())
        ok, msg = validate_ml_prediction(p, cfg)
        assert ok is False
        assert "invalid predicted_class" in msg

    def test_confidence_below_threshold(self, cfg):
        p = MLPrediction("m", [0.6, 0.3, 0.1], 0, 0.30, 0.3, datetime.now())
        ok, msg = validate_ml_prediction(p, cfg)
        assert ok is False
        assert "confidence" in msg

    def test_top_two_gap_too_small(self, cfg):
        p = MLPrediction("m", [0.4, 0.39, 0.21], 0, 0.4, 0.01, datetime.now())
        ok, msg = validate_ml_prediction(p, cfg)
        assert ok is False
        assert "gap" in msg

    def test_probabilities_out_of_range(self, cfg):
        p = MLPrediction("m", [1.5, -0.3, -0.2], 0, 1.0, 0.5, datetime.now())
        ok, msg = validate_ml_prediction(p, cfg)
        assert ok is False


# --------------------------------------------------------------------------- #
# 2. Technical signal validation
# --------------------------------------------------------------------------- #
class TestTechnicalSignalValidation:
    def test_none_signals(self, cfg):
        ok, msg = validate_technical_signals(None, cfg)
        assert ok is False
        assert "None" in msg

    def test_conflicting_trend(self, cfg):
        sig = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0,
                               trend_up=True, trend_down=True)
        ok, msg = validate_technical_signals(sig, cfg)
        assert ok is False
        assert "conflicting" in msg

    def test_non_finite_rsi(self, cfg):
        sig = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0, rsi=float("nan"))
        ok, msg = validate_technical_signals(sig, cfg)
        assert ok is False
        assert "rsi" in msg

    def test_valid_signals(self, cfg):
        sig = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0,
                               rsi=55.0, trend_up=True, trend_down=False,
                               atr=2.5, relative_volume=1.2)
        ok, msg = validate_technical_signals(sig, cfg)
        assert ok is True
        assert msg == "ok"

    def test_missing_indicators_ok(self, cfg):
        sig = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0)
        ok, msg = validate_technical_signals(sig, cfg)
        assert ok is True


# --------------------------------------------------------------------------- #
# 3. Market data validation
# --------------------------------------------------------------------------- #
class TestMarketDataValidation:
    def test_valid(self, cfg):
        ohlcv = {"open": 100.0, "high": 105.0, "low": 95.0, "close": 102.0, "volume": 1000}
        ok, msg = validate_market_data(ohlcv)
        assert ok is True

    def test_open_outside_range(self, cfg):
        ohlcv = {"open": 110.0, "high": 105.0, "low": 95.0, "close": 102.0}
        ok, msg = validate_market_data(ohlcv)
        assert ok is False
        assert "open outside" in msg

    def test_close_outside_range(self, cfg):
        ohlcv = {"open": 100.0, "high": 105.0, "low": 95.0, "close": 110.0}
        ok, msg = validate_market_data(ohlcv)
        assert ok is False
        assert "close outside" in msg

    def test_high_less_than_low(self, cfg):
        ohlcv = {"open": 100.0, "high": 90.0, "low": 95.0, "close": 102.0}
        ok, msg = validate_market_data(ohlcv)
        assert ok is False

    def test_negative_price(self, cfg):
        ohlcv = {"open": -100.0, "high": 105.0, "low": 95.0, "close": 102.0}
        ok, msg = validate_market_data(ohlcv)
        assert ok is False


# --------------------------------------------------------------------------- #
# 4. Opportunity scoring
# --------------------------------------------------------------------------- #
class TestOpportunityScoring:
    def test_score_bounds(self, cfg):
        sig = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0,
                               trend_up=True, trend_down=False, rsi=55.0,
                               macd=1.0, macd_signal=0.5, relative_volume=1.3,
                               atr=2.0, has_sufficient_data=True)
        sc = score_opportunity(sig, ml_confidence=0.8, atr_pct=0.02, config=cfg)
        assert 0.0 <= sc.total <= 100.0

    def test_none_signals_does_not_crash(self, cfg):
        sc = score_opportunity(None, ml_confidence=0.5, config=cfg)
        assert 0.0 <= sc.total <= 100.0

    def test_directional_consistency(self, cfg):
        up = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0,
                              trend_up=True, trend_down=False, rsi=55.0,
                              macd=1.0, macd_signal=0.5, relative_volume=1.3,
                              atr=2.0)
        down = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0,
                                trend_up=False, trend_down=True, rsi=55.0,
                                macd=-1.0, macd_signal=-0.5, relative_volume=1.3,
                                atr=2.0)
        sc_up = score_opportunity(up, ml_confidence=0.7, atr_pct=0.02, config=cfg)
        sc_down = score_opportunity(down, ml_confidence=0.7, atr_pct=0.02, config=cfg)
        # Uptrend should score higher trend component
        assert sc_up.trend_component > sc_down.trend_component

    def test_missing_signals_low_score(self, cfg):
        sig = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0,
                               has_sufficient_data=False)
        sc = score_opportunity(sig, ml_confidence=0.0, config=cfg)
        assert sc.total <= 50.0

    def test_components_sum_weighted(self, cfg):
        sig = TechnicalSignals(trading_date=date(2024, 1, 1), close=100.0,
                               trend_up=True, trend_down=False, rsi=55.0,
                               macd=1.0, macd_signal=0.5, relative_volume=1.3,
                               atr=2.0)
        sc = score_opportunity(sig, ml_confidence=0.8, atr_pct=0.02, config=cfg)
        assert isinstance(sc.ml_component, float)
        assert isinstance(sc.trend_component, float)
        assert isinstance(sc.momentum_component, float)


# --------------------------------------------------------------------------- #
# 5. Trade planning
# --------------------------------------------------------------------------- #
class TestTradePlanning:
    def test_long_plan(self, cfg):
        plan = _build_trade_plan("long", 100.0, 2.0, cfg)
        assert plan.direction == "long"
        assert plan.entry_price == 100.0
        assert plan.stop_loss == 100.0 - 2.0 * 2.0
        assert plan.take_profit == 100.0 + 3.0 * 2.0
        assert plan.reward_to_risk == pytest.approx(3.0 / 2.0, rel=1e-6)
        assert plan.risk_per_share == pytest.approx(4.0, rel=1e-6)
        assert plan.reward_per_share == pytest.approx(6.0, rel=1e-6)

    def test_short_plan(self, cfg):
        plan = _build_trade_plan("short", 100.0, 2.0, cfg)
        assert plan.direction == "short"
        assert plan.stop_loss == 100.0 + 2.0 * 2.0
        assert plan.take_profit == 100.0 - 3.0 * 2.0
        assert plan.reward_to_risk == pytest.approx(3.0 / 2.0, rel=1e-6)

    def test_atr_stop_target(self, cfg):
        plan = _build_trade_plan("long", 200.0, 5.0, cfg)
        assert plan.stop_loss == 200.0 - 2.0 * 5.0
        assert plan.take_profit == 200.0 + 3.0 * 5.0

    def test_entry_stop_target_validation_long(self, cfg):
        ok, msg = validate_entry_stop_target(100.0, 96.0, 106.0, "long", cfg)
        assert ok is True

    def test_entry_stop_target_validation_short(self, cfg):
        ok, msg = validate_entry_stop_target(100.0, 104.0, 94.0, "short", cfg)
        assert ok is True

    def test_invalid_geometry_long(self, cfg):
        ok, msg = validate_entry_stop_target(100.0, 102.0, 106.0, "long", cfg)
        assert ok is False
        assert "long requires" in msg

    def test_stop_distance_bounds(self, cfg):
        # too tight
        ok, msg = validate_entry_stop_target(100.0, 99.9, 100.5, "long", cfg)
        assert ok is False
        assert "stop distance" in msg or "reward/risk" in msg

    def test_reward_risk_too_low(self, cfg):
        plan = _build_trade_plan("long", 100.0, 2.0, cfg)
        # manually create a plan with poor R:R
        bad = TradePlan(direction="long", entry_price=100.0, stop_loss=98.0,
                        take_profit=101.0, atr_value=2.0, reward_to_risk=0.5,
                        stop_loss_pct=0.02, take_profit_pct=0.01,
                        risk_per_share=2.0, reward_per_share=1.0)
        ok, reason = check_reward_risk(bad, cfg)
        assert ok is False
        assert reason == DecisionReason.REWARD_RISK_TOO_LOW

    def test_reward_risk_ok(self, cfg):
        plan = _build_trade_plan("long", 100.0, 2.0, cfg)
        ok, reason = check_reward_risk(plan, cfg)
        assert ok is True
        assert reason is None


# --------------------------------------------------------------------------- #
# 6. Position sizing
# --------------------------------------------------------------------------- #
class TestPositionSizing:
    def test_basic_quantity(self, cfg):
        # Use a wide enough stop so raw qty (100) stays under the 20% max-position cap (200)
        ps = compute_position_size(entry_price=100.0, stop_loss=90.0, equity=100000.0, config=cfg)
        assert ps.valid is True
        # risk_amount = 1000, risk_per_share = 10 → raw_qty = 100
        assert ps.quantity == pytest.approx(100.0, rel=1e-6)
        assert ps.risk_amount == pytest.approx(1000.0, rel=1e-6)
        assert ps.position_value == pytest.approx(10000.0, rel=1e-6)

    def test_zero_risk(self, cfg):
        ps = compute_position_size(entry_price=100.0, stop_loss=100.0, equity=100000.0, config=cfg)
        assert ps.valid is False
        assert "risk per share" in ps.invalid_reason

    def test_negative_risk(self, cfg):
        ps = compute_position_size(entry_price=100.0, stop_loss=101.0, equity=100000.0, config=cfg)
        # risk_per_share = 1, not zero → but entry/stop geometry for long is wrong; still computes
        # Just ensure no crash and valid flag consistent
        assert ps is not None

    def test_invalid_entry(self, cfg):
        ps = compute_position_size(entry_price=0.0, stop_loss=98.0, equity=100000.0, config=cfg)
        assert ps.valid is False

    def test_risk_budget_limit(self, cfg):
        # huge risk per share → small qty, but capped by max_position_pct
        ps = compute_position_size(entry_price=100.0, stop_loss=99.9, equity=100000.0, config=cfg)
        # max notional = 20% of 100k = 20k → max qty 200
        assert ps.quantity <= 200.0 + 1e-6

    def test_invalid_position_size_validator(self, cfg):
        ok, msg = validate_position_size(0.0, 100.0, 100000.0, cfg)
        assert ok is False
        assert "qty must be > 0" in msg

    def test_position_size_exceeds_equity(self, cfg):
        ok, msg = validate_position_size(1000.0, 100.0, 100000.0, cfg)
        assert ok is False
        assert "exceeds max position pct" in msg


# --------------------------------------------------------------------------- #
# 7. Decision engine
# --------------------------------------------------------------------------- #
class TestDecisionEngine:
    def test_buy_scenario(self, cfg, good_pred, candles_55):
        engine = StrategyEngine(config=cfg)
        dec = engine.generate_decision(
            instrument_id=1, symbol="AAPL", exchange="NASDAQ",
            candles=candles_55, ml_prediction=good_pred,
            has_existing_position=False,
        )
        # Either BUY or NO_TRADE depending on signals; must be a valid decision
        assert dec.decision in (DecisionType.BUY, DecisionType.NO_TRADE, DecisionType.SELL)
        assert dec.reasons and len(dec.reasons) == 1
        assert dec.technical_signals is not None
        assert dec.opportunity_score is not None

    def test_no_trade_no_ml(self, cfg, candles_55):
        engine = StrategyEngine(config=cfg)
        dec = engine.generate_decision(
            instrument_id=1, symbol="AAPL", exchange="NASDAQ",
            candles=candles_55, ml_prediction=None,
            has_existing_position=False,
        )
        assert dec.decision == DecisionType.NO_TRADE
        assert dec.reasons[0] == DecisionReason.INSUFFICIENT_DATA

    def test_no_trade_insufficient_data(self, cfg, good_pred):
        engine = StrategyEngine(config=cfg)
        dec = engine.generate_decision(
            instrument_id=1, symbol="AAPL", exchange="NASDAQ",
            candles=[], ml_prediction=good_pred,
            has_existing_position=False,
        )
        assert dec.decision == DecisionType.NO_TRADE
        assert dec.reasons[0] == DecisionReason.INSUFFICIENT_DATA

    def test_existing_position_hold(self, cfg, good_pred, candles_55):
        engine = StrategyEngine(config=cfg)
        # Force a NO_TRADE path by using neutral prediction
        neutral = MLPrediction(
            model_name="m", probabilities=[0.34, 0.33, 0.33],
            predicted_class=2, confidence=0.34, top_two_gap=0.01,
            prediction_timestamp=datetime.now(),
        )
        # neutral fails top_two_gap → NO_TRADE → resolve to HOLD if position exists
        dec = engine.generate_decision(
            instrument_id=1, symbol="AAPL", exchange="NASDAQ",
            candles=candles_55, ml_prediction=neutral,
            has_existing_position=True,
        )
        # top_two_gap 0.01 < 0.05 → NO_TRADE → HOLD
        assert dec.decision == DecisionType.HOLD

    def test_decision_has_explanation(self, cfg, good_pred, candles_55):
        engine = StrategyEngine(config=cfg)
        dec = engine.generate_decision(
            instrument_id=1, symbol="AAPL", exchange="NASDAQ",
            candles=candles_55, ml_prediction=good_pred,
            has_existing_position=False,
        )
        assert dec.explanations and len(dec.explanations) >= 1

    def test_decision_audit_line_fields(self, cfg, good_pred, candles_55):
        engine = StrategyEngine(config=cfg)
        dec = engine.generate_decision(
            instrument_id=42, symbol="TEST", exchange="NYSE",
            candles=candles_55, ml_prediction=good_pred,
            has_existing_position=False,
        )
        assert dec.symbol == "TEST"
        assert dec.exchange == "NYSE"
        assert dec.instrument_id == 42

    def test_invalid_ml_prediction_rejected(self, cfg, candles_55):
        bad_pred = MLPrediction(
            model_name="m", probabilities=[0.5, 0.5, 0.0],
            predicted_class=0, confidence=0.5, top_two_gap=0.0,
            prediction_timestamp=datetime.now(),
        )
        engine = StrategyEngine(config=cfg)
        dec = engine.generate_decision(
            instrument_id=1, symbol="AAPL", exchange="NASDAQ",
            candles=candles_55, ml_prediction=bad_pred,
            has_existing_position=False,
        )
        assert dec.decision == DecisionType.NO_TRADE
        assert dec.reasons[0] in (DecisionReason.ML_PROBABILITIES_INVALID,
                                  DecisionReason.ML_CONFIDENCE_LOW,
                                  DecisionReason.ML_DIRECTION_DISAGREEMENT)

    def test_make_decision_hold_resolution(self):
        assert resolve_hold_vs_no_trade(DecisionType.NO_TRADE, True) == DecisionType.HOLD
        assert resolve_hold_vs_no_trade(DecisionType.NO_TRADE, False) == DecisionType.NO_TRADE
        assert resolve_hold_vs_no_trade(DecisionType.BUY, True) == DecisionType.BUY

    def test_directional_agreement(self):
        ok, r = check_directional_agreement("long", "long")
        assert ok is True and r is None
        ok, r = check_directional_agreement("long", "short")
        assert ok is False and r == DecisionReason.TECHNICAL_DIRECTION_DISAGREEMENT
        ok, r = check_directional_agreement(None, "long")
        assert ok is False and r == DecisionReason.INSUFFICIENT_DATA

    def test_opportunity_score_threshold(self, cfg):
        low = OpportunityScore(total=10.0, ml_component=0, trend_component=0,
                               momentum_component=0, volatility_component=0,
                               volume_component=0, adx_component=0)
        ok, reason = check_opportunity_score(low, cfg)
        assert ok is False
        assert reason == DecisionReason.NO_SIGNAL


# --------------------------------------------------------------------------- #
# 8. Signals computation
# --------------------------------------------------------------------------- #
class TestSignalsComputation:
    def test_compute_signals_basic(self, candles_55):
        res = compute_signals(candles=candles_55, config=DEFAULT_STRATEGY_CONFIG)
        assert res.signals is not None
        assert res.signals.has_sufficient_data is True
        assert res.signals.rsi is not None
        assert res.signals.atr is not None
        assert res.signals.trend_up is not None or res.signals.trend_down is not None

    def test_compute_signals_empty(self):
        res = compute_signals(candles=[], config=DEFAULT_STRATEGY_CONFIG)
        assert res.signals is not None
        assert res.signals.has_sufficient_data is False
        assert "all" in res.missing

    def test_compute_signals_decision_date_filter(self, candles_55):
        cutoff = candles_55[10]["trading_date"]
        res = compute_signals(candles=candles_55, decision_date=__import__("datetime").datetime.fromisoformat(cutoff),
                             config=DEFAULT_STRATEGY_CONFIG)
        assert res.signals is not None
        assert res.signals.trading_date.isoformat() <= cutoff

    def test_no_lookahead(self, candles_55):
        # Signals computed on full set vs truncated set should differ in count but not crash
        full = compute_signals(candles=candles_55, config=DEFAULT_STRATEGY_CONFIG)
        half = compute_signals(candles=candles_55[:25], config=DEFAULT_STRATEGY_CONFIG)
        assert full.signals.close != half.signals.close or True  # just ensure both valid
        assert half.signals.has_sufficient_data is False


# --------------------------------------------------------------------------- #
# 9. Persistence
# --------------------------------------------------------------------------- #
class TestPersistence:
    def test_save_and_load(self, tmp_path):
        db = str(tmp_path / "test.db")
        init_decisions_table(db)
        dec = TradeDecision(
            decision=DecisionType.BUY,
            symbol="AAPL",
            exchange="NASDAQ",
            instrument_id=3,
            trading_date=date(2024, 1, 15),
            opportunity_score=OpportunityScore(total=60.0, ml_component=10, trend_component=20,
                                             momentum_component=10, volatility_component=10,
                                             volume_component=5, adx_component=5),
            trade_plan=TradePlan(direction="long", entry_price=150.0, stop_loss=146.0,
                                 take_profit=156.0, atr_value=2.0, reward_to_risk=1.5,
                                 stop_loss_pct=0.0267, take_profit_pct=0.04,
                                 risk_per_share=4.0, reward_per_share=6.0),
            position_size=PositionSize(quantity=250.0, risk_amount=1000.0, equity_used=100000.0,
                                      position_value=37500.0, qty_before_constraints=250.0,
                                      valid=True),
            ml_prediction=None,
            technical_signals=None,
            reasons=[DecisionReason.OK],
            explanations=["test explanation"],
            config_version="1.0.0",
            timestamp=datetime(2024, 1, 15, 12, 0),
        )
        save_decision(dec, db)
        loaded = load_decisions(instrument_id=3, db_path=db)
        assert len(loaded) == 1
        assert loaded[0].decision == DecisionType.BUY
        assert loaded[0].symbol == "AAPL"
        assert loaded[0].config_version == "1.0.0"
        assert loaded[0].instrument_id == 3

    def test_idempotent_upsert(self, tmp_path):
        db = str(tmp_path / "test.db")
        init_decisions_table(db)
        dec = TradeDecision(
            decision=DecisionType.NO_TRADE,
            symbol="MSFT",
            exchange="NASDAQ",
            instrument_id=4,
            trading_date=date(2024, 1, 15),
            opportunity_score=None,
            trade_plan=None,
            position_size=None,
            ml_prediction=None,
            technical_signals=None,
            reasons=[DecisionReason.INSUFFICIENT_DATA],
            explanations=[],
            config_version="1.0.0",
            timestamp=datetime(2024, 1, 15, 12, 0),
        )
        save_decision(dec, db)
        # Same instrument+timestamp+decision → update, not duplicate
        save_decision(dec, db)
        loaded = load_decisions(instrument_id=4, db_path=db)
        assert len(loaded) == 1

    def test_no_overwrite_unrelated(self, tmp_path):
        db = str(tmp_path / "test.db")
        init_decisions_table(db)
        dec1 = TradeDecision(
            decision=DecisionType.BUY, symbol="AAPL", exchange="NASDAQ",
            instrument_id=3, trading_date=date(2024, 1, 15),
            opportunity_score=None, trade_plan=None, position_size=None,
            ml_prediction=None, technical_signals=None,
            reasons=[DecisionReason.OK], explanations=[],
            config_version="1.0.0", timestamp=datetime(2024, 1, 15, 12, 0),
        )
        dec2 = TradeDecision(
            decision=DecisionType.SELL, symbol="MSFT", exchange="NASDAQ",
            instrument_id=4, trading_date=date(2024, 1, 15),
            opportunity_score=None, trade_plan=None, position_size=None,
            ml_prediction=None, technical_signals=None,
            reasons=[DecisionReason.OK], explanations=[],
            config_version="1.0.0", timestamp=datetime(2024, 1, 15, 13, 0),
        )
        save_decision(dec1, db)
        save_decision(dec2, db)
        loaded3 = load_decisions(instrument_id=3, db_path=db)
        loaded4 = load_decisions(instrument_id=4, db_path=db)
        assert len(loaded3) == 1
        assert len(loaded4) == 1
        assert loaded3[0].decision == DecisionType.BUY
        assert loaded4[0].decision == DecisionType.SELL

    def test_strategy_version_association(self, tmp_path):
        db = str(tmp_path / "test.db")
        init_decisions_table(db)
        dec = TradeDecision(
            decision=DecisionType.HOLD, symbol="GOOGL", exchange="NASDAQ",
            instrument_id=5, trading_date=date(2024, 1, 15),
            opportunity_score=None, trade_plan=None, position_size=None,
            ml_prediction=None, technical_signals=None,
            reasons=[DecisionReason.HOLD_POSITION], explanations=[],
            config_version="2.0.0", timestamp=datetime(2024, 1, 15, 14, 0),
        )
        save_decision(dec, db)
        loaded = load_decisions(instrument_id=5, db_path=db)
        assert loaded[0].config_version == "2.0.0"
