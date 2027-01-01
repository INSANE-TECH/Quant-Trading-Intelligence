"""Day 6: Structured reporting for backtest results (JSON/HTML/text)."""
from __future__ import annotations

from typing import Optional, Dict, Any


def summarize(result) -> Dict[str, Any]:
    """Return a plain-text/dict summary of a BacktestResult."""
    return {
        "backtest_id": result.backtest_id,
        "instrument": f"{getattr(result, 'symbol', '')} ({getattr(result, 'exchange', '')})",
        "start_date": str(result.start_date),
        "end_date": str(result.end_date),
        "initial_equity": result.initial_equity,
        "final_equity": result.final_equity,
        "total_return": result.total_return,
        "total_trades": result.total_trades,
        "winning_trades": result.winning_trades,
        "losing_trades": result.losing_trades,
        "win_rate": result.win_rate,
        "profit_factor": result.profit_factor,
        "max_drawdown": result.max_drawdown,
        "total_commission": result.total_commission,
        "total_slippage": result.total_slippage,
        "benchmark_return": result.benchmark_return,
        "benchmark_equity": result.benchmark_equity,
        "metadata": result.metadata,
    }


def to_text(result, summary: Optional[Dict[str, Any]] = None) -> str:
    s = summary or summarize(result)
    lines = [
        "=" * 50,
        "BACKTEST RESULT",
        "=" * 50,
        f"Backtest ID : {s['backtest_id']}",
        f"Instrument  : {s['instrument']}",
        f"Period      : {s['start_date']} to {s['end_date']}",
        "-" * 50,
        f"Initial Equity   : {s['initial_equity']:,.2f}",
        f"Final Equity     : {s['final_equity']:,.2f}",
        f"Total Return     : {s['total_return']*100:+.2f}%",
        f"Benchmark Return : {(s['benchmark_return'] or 0)*100:+.2f}%",
        f"Max Drawdown     : {s['max_drawdown']*100:.2f}%",
        "-" * 50,
        f"Total Trades     : {s['total_trades']}",
        f"Winning Trades   : {s['winning_trades']}",
        f"Losing Trades    : {s['losing_trades']}",
        f"Win Rate         : {s['win_rate']*100:.2f}%",
        f"Profit Factor    : {s['profit_factor']:.2f}",
        f"Total Commission : {s['total_commission']:,.2f}",
        f"Total Slippage   : {s['total_slippage']:,.2f}",
        "=" * 50,
    ]
    return "\n".join(lines)


def to_html(result, summary: Optional[Dict[str, Any]] = None) -> str:
    s = summary or summarize(result)
    pf = s["profit_factor"]
    pf_disp = "\u221e" if pf == float("inf") else f"{pf:.2f}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Backtest Result - {s['backtest_id']}</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 2rem; background:#fafafa; }}
  h1 {{ font-size: 1.5rem; margin-bottom: .5rem; }}
  table {{ border-collapse: collapse; width: 100%; max-width: 640px; margin-top: .5rem; }}
  th, td {{ border: 1px solid #ccc; padding: .4rem .8rem; text-align: left; }}
  th {{ background: #eaeaea; }}
  .total-return {{ color: {'green' if s['total_return'] >= 0 else 'red'}; font-weight: bold; }}
  .header {{ margin-bottom: 1rem; }}
</style>
</head>
<body>
<h1 class="header">Backtest Result</h1>
<table>
  <tr><th>Backtest ID</th><td>{s['backtest_id']}</td></tr>
  <tr><th>Instrument</th><td>{s['instrument']}</td></tr>
  <tr><th>Period</th><td>{s['start_date']} to {s['end_date']}</td></tr>
  <tr><th>Initial Equity</th><td>{s['initial_equity']:,.2f}</td></tr>
  <tr><th>Final Equity</th><td>{s['final_equity']:,.2f}</td></tr>
  <tr><th class="total-return">Total Return</th><td class="total-return">{s['total_return']*100:+.2f}%</td></tr>
  <tr><th>Benchmark Return</th><td>{(s['benchmark_return'] or 0)*100:+.2f}%</td></tr>
  <tr><th>Max Drawdown</th><td>{s['max_drawdown']*100:.2f}%</td></tr>
  <tr><th>Total Trades</th><td>{s['total_trades']}</td></tr>
  <tr><th>Winning Trades</th><td>{s['winning_trades']}</td></tr>
  <tr><th>Losing Trades</th><td>{s['losing_trades']}</td></tr>
  <tr><th>Win Rate</th><td>{s['win_rate']*100:.2f}%</td></tr>
  <tr><th>Profit Factor</th><td>{pf_disp}</td></tr>
  <tr><th>Total Commission</th><td>{s['total_commission']:,.2f}</td></tr>
  <tr><th>Total Slippage</th><td>{s['total_slippage']:,.2f}</td></tr>
</table>
</body>
</html>"""

