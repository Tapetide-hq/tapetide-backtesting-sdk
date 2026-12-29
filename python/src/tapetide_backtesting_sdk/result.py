"""What a finished backtest gives back."""

from __future__ import annotations

import json
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import telemetry
from .analysis import Trades, import_pandas, max_drawdown
from .trades import own_orders, pair

if TYPE_CHECKING:
    import pandas

_FORMAT = 1


class Result:
    """The headline figures come from Tapetide. `trades` can be filtered and regrouped here."""

    def __init__(self, raw: dict[str, Any], request: dict[str, Any], run_ids: Sequence[str]):
        days = [{"date": day["date"], "equity_paise": day["equity_paise"]} for day in raw["sessions"]]
        self._raw = {**raw, "trades": own_orders(raw["trades"]), "sessions": days}
        self.request, self.run_ids = request, list(run_ids)

    @property
    def net_pnl(self) -> float:
        """Profit or loss in rupees, after fees and slippage."""
        return self._totals["net_pnl_paise"] / 100

    @property
    def fees(self) -> float:
        return self._raw["costs"]["fees_paise"] / 100

    @property
    def slippage(self) -> float:
        return self._raw["costs"]["slippage_paise"] / 100

    @property
    def trade_count(self) -> int:
        return self._raw["trade_stats"]["round_trips"]["count"]

    @property
    def win_rate_pct(self) -> float | None:
        return self.trades.stats.win_rate_pct

    @property
    def max_drawdown(self) -> float:
        """The deepest fall of the account from its highest day-end value, in rupees."""
        return max_drawdown(day["pnl"] for day in self.daily)

    @cached_property
    def trades(self) -> Trades:
        """Every completed trade. A position still open on the last day is not in here."""
        telemetry.used("trades")
        return Trades(pair(self._raw["trades"]))

    @cached_property
    def daily(self) -> list[dict[str, Any]]:
        """One row a trading day: `date`, `pnl` and `equity` (the account's value at the close)."""
        rows, before = [], self._raw["opening_capital"]["paise"]
        for day in self._raw["sessions"]:
            rows.append({"date": day["date"], "pnl": (day["equity_paise"] - before) / 100, "equity": day["equity_paise"] / 100})
            before = day["equity_paise"]
        return rows

    @property
    def caveats(self) -> list[str]:
        """What these numbers do not cover. Show them next to the result."""
        coverage = self._raw.get("coverage", {})
        notes = [*(self._raw.get("warnings") or []), *(coverage.get("derived_lot_symbols") or [])]
        if self._raw["trade_stats"].get("open_at_window_end", {}).get("round_trips"):
            notes.append("A position was still open on the last day, so part of the profit or loss is not final.")
        return [*notes, self._raw["disclosure"], "Past results are simulated and do not predict future results."]

    @property
    def summary(self) -> dict[str, Any]:
        """Everything Tapetide reported except the trade and day lists: capital, coverage, breakdowns."""
        return {key: value for key, value in self._raw.items() if key not in ("trades", "sessions")}

    def to_pandas(self) -> pandas.DataFrame:
        """The daily rows as a DataFrame. For trades use `result.trades.to_pandas()`."""
        telemetry.used("to_pandas")
        pandas = import_pandas()
        return pandas.DataFrame(self.daily).assign(date=lambda d: pandas.to_datetime(d["date"])).set_index("date")

    def save(self, path: str | Path) -> None:
        """Keep the result. Tapetide deletes its own copy after 24 hours."""
        telemetry.used("save")
        saved = {"format": _FORMAT, "run_ids": self.run_ids, "request": self.request, "result": self._raw}
        Path(path).write_text(json.dumps(saved), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> Result:
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
        if saved.get("format") != _FORMAT:
            raise ValueError("This file was not saved by this version of the Tapetide Backtesting SDK.")
        return cls(saved["result"], saved["request"], saved["run_ids"])

    @property
    def _totals(self) -> dict[str, Any]:
        return self._raw["trade_stats"]["reconciliation"]

    def __repr__(self) -> str:
        return (
            f"<Result {self.request.get('underlying')} {self.request.get('from')} to {self.request.get('to')}: "
            f"net P&L Rs {self.net_pnl:,.2f} after Rs {self.fees:,.2f} fees, {self.trade_count} trades, "
            f"worst fall Rs {self.max_drawdown:,.2f}>"
        )
