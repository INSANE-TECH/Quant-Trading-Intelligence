"""Day 6: Backtesting Engine for Quant Trading Intelligence."""

from app.backtesting.config import BacktestConfig, DEFAULT_BACKTEST_CONFIG
from app.backtesting.engine import BacktestEngine
from app.backtesting.models import BacktestResult, Trade, EquityPoint
from app.backtesting.persistence import save_backtest, load_backtest, list_backtests, init_backtest_tables
from app.backtesting.reporting import summarize, to_text, to_html

__all__ = [
    "BacktestConfig",
    "DEFAULT_BACKTEST_CONFIG",
    "BacktestEngine",
    "BacktestResult",
    "Trade",
    "EquityPoint",
    "save_backtest",
    "load_backtest",
    "list_backtests",
    "init_backtest_tables",
    "summarize",
    "to_text",
    "to_html",
]
