"""Numbers worked out on the user's computer from the strategy's own trades."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from .trades import Trade

if TYPE_CHECKING:
    import pandas

_GROUPS: dict[str, Callable[[Trade], Any]] = {
    "weekday": lambda trade: trade.weekday,
    "month": lambda trade: trade.month,
    "year": lambda trade: trade.exit_date[:4],
    "exit_reason": lambda trade: trade.exit_reason,
    "days_to_expiry": lambda trade: trade.days_to_expiry,
    "kind": lambda trade: trade.kind,
    "side": lambda trade: trade.side,
    "symbol": lambda trade: trade.symbol,
}


@dataclass(frozen=True)
class Stats:
    """`None` means the figure cannot be worked out, never zero."""

    net_pnl: float
    fees: float
    trades: int
    win_rate_pct: float | None
    average_win: float | None
    average_loss: float | None
    profit_factor: float | None
    max_drawdown: float  # rupees, on the running total at each day's end
    best_day: float | None
    worst_day: float | None


class Trades:
    """A set of trades you can filter, group and re-cost without running the test again."""

    def __init__(self, trades: Iterable[Trade]):
        self._trades = tuple(trades)

    def __iter__(self):
        return iter(self._trades)

    def __len__(self) -> int:
        return len(self._trades)

    def __getitem__(self, index: int) -> Trade:
        return self._trades[index]

    def filter(self, keep: Callable[[Trade], bool]) -> Trades:
        """Only some trades: `trades.filter(lambda t: t.weekday != "Fri")`."""
        return Trades(trade for trade in self._trades if keep(trade))

    def adjust(self, change: Callable[[Trade], float]) -> Trades:
        """Add rupees to each trade's P&L: `trades.adjust(lambda t: -0.5 * t.quantity)` for extra slippage."""
        return Trades(replace(trade, pnl=round(trade.pnl + change(trade), 2)) for trade in self._trades)

    def group_by(self, key: str | Callable[[Trade], Any]) -> dict[Any, Trades]:
        """Split by "weekday", "month", "year", "exit_reason", "days_to_expiry", "kind", "side", "symbol", or a function."""
        if isinstance(key, str) and key not in _GROUPS:
            raise ValueError(f"Unknown group {key!r}. Use a function, or one of: {', '.join(_GROUPS)}.")
        choose = _GROUPS[key] if isinstance(key, str) else key
        groups: dict[Any, list[Trade]] = defaultdict(list)
        for trade in self._trades:
            groups[choose(trade)].append(trade)
        return {name: Trades(items) for name, items in groups.items()}

    def daily_pnl(self) -> dict[str, float]:
        """Net P&L by exit date."""
        days: dict[str, float] = defaultdict(float)
        for trade in self._trades:
            days[trade.exit_date] += trade.pnl
        return {day: round(days[day], 2) for day in sorted(days)}

    @property
    def stats(self) -> Stats:
        pnls = [trade.pnl for trade in self._trades]
        wins, losses = [p for p in pnls if p > 0], [p for p in pnls if p < 0]
        days = list(self.daily_pnl().values())
        return Stats(
            net_pnl=round(math.fsum(pnls), 2),
            fees=round(math.fsum(trade.fees for trade in self._trades), 2),
            trades=len(pnls),
            win_rate_pct=round(100 * len(wins) / len(pnls), 2) if pnls else None,
            average_win=_mean(wins),
            average_loss=_mean(losses),
            profit_factor=round(math.fsum(wins) / -math.fsum(losses), 4) if losses else None,
            max_drawdown=max_drawdown(days),
            best_day=max(days, default=None),
            worst_day=min(days, default=None),
        )

    def to_pandas(self) -> pandas.DataFrame:
        pandas = import_pandas()
        frame = pandas.DataFrame([vars(trade) for trade in self._trades], columns=list(Trade.__dataclass_fields__))
        for column in ("entry_date", "exit_date", "expiry"):
            frame[column] = pandas.to_datetime(frame[column])
        return frame


def max_drawdown(daily_pnl: Iterable[float]) -> float:
    """The deepest fall of the running total from its highest point so far, in rupees."""
    total = peak = deepest = 0.0
    for pnl in daily_pnl:
        total += pnl
        peak = max(peak, total)
        deepest = max(deepest, peak - total)
    return round(deepest, 2)


def import_pandas() -> Any:
    try:
        import pandas
    except ImportError:
        raise ImportError('This needs pandas: pip install "tapetide-backtesting-sdk[pandas]"') from None
    return pandas


def _mean(values: list[float]) -> float | None:
    return round(math.fsum(values) / len(values), 2) if values else None
