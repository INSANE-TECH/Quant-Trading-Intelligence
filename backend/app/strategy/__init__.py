"""Quant Trading Intelligence - Strategy Engine & Trade Decision System.

Day 5 module. Provides deterministic, explainable BUY/SELL/HOLD/NO_TRADE
decisions from ML predictions, technical signals, and risk parameters.

This module does NOT execute trades, place orders, or interact with brokers.
It only produces decision objects that downstream systems (Day 6+) may consume.
"""
from .config import StrategyConfig, DEFAULT_STRATEGY_CONFIG
from .models import (
    DecisionType,
    DecisionReason,
    MLPrediction,
    TechnicalSignals,
    OpportunityScore,
    TradePlan,
    PositionSize,
    TradeDecision,
)
from .engine import StrategyEngine
from .signals import compute_signals, SignalResult
from .scoring import score_opportunity
from .rules import make_decision, check_directional_agreement, resolve_hold_vs_no_trade
from .position_sizing import compute_position_size
from .explanations import build_full_explanation, build_audit_line
from .persistence import save_decision, get_decisions_for_instrument, get_latest_decision, init_decisions_table
from .validation import (
    validate_ml_prediction,
    validate_technical_signals,
    validate_market_data,
    validate_entry_stop_target,
    validate_position_size,
)

__all__ = [
    # Config
    "StrategyConfig",
    "DEFAULT_STRATEGY_CONFIG",
    # Models
    "DecisionType",
    "DecisionReason",
    "MLPrediction",
    "TechnicalSignals",
    "OpportunityScore",
    "TradePlan",
    "PositionSize",
    "TradeDecision",
    # Engine
    "StrategyEngine",
    # Signals
    "compute_signals",
    "SignalResult",
    # Scoring
    "score_opportunity",
    # Rules
    "make_decision",
    "check_directional_agreement",
    "resolve_hold_vs_no_trade",
    # Position Sizing
    "compute_position_size",
    # Explanations
    "build_full_explanation",
    "build_audit_line",
    # Persistence
    "save_decision",
    "get_decisions_for_instrument",
    "get_latest_decision",
    "init_decisions_table",
    # Validation
    "validate_ml_prediction",
    "validate_technical_signals",
    "validate_market_data",
    "validate_entry_stop_target",
    "validate_position_size",
]