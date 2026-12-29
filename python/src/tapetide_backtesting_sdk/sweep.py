"""Several versions of one strategy, side by side."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from itertools import product
from typing import Any

from .analysis import import_pandas
from .result import Result

_FEW_TRADES = 30
_SMALL_LEAD = 0.10


def combinations(grid: dict[str, Sequence[Any]]) -> list[dict[str, Any]]:
    if not grid or not all(grid.values()):
        raise ValueError('Give at least one setting with values, such as {"stop_loss_pct": [20, 30]}.')
    return [dict(zip(grid, values)) for values in product(*grid.values())]


class Sweep:
    """The runs in grid order. `ranked()` puts the highest net P&L first."""

    def __init__(self, runs: list[tuple[dict[str, Any], Result]]):
        self.runs = runs

    def __iter__(self) -> Iterator[tuple[dict[str, Any], Result]]:
        return iter(self.runs)

    def __len__(self) -> int:
        return len(self.runs)

    def ranked(self) -> list[tuple[dict[str, Any], Result]]:
        return sorted(self.runs, key=lambda run: run[1].net_pnl, reverse=True)

    @property
    def warning(self) -> str | None:
        """Why the best version may just be luck. Always show it with the best version."""
        if len(self.runs) < 2:
            return None
        first, second = (run[1] for run in self.ranked()[:2])
        size = max(abs(first.net_pnl), abs(second.net_pnl))
        reasons = []
        if first.trade_count < _FEW_TRADES:
            reasons.append(f"it made only {first.trade_count} trades")
        if size == 0 or (first.net_pnl - second.net_pnl) / size < _SMALL_LEAD:
            reasons.append("it beat the next one by less than 10%")
        if not reasons:
            return None
        return f"Picked from {len(self.runs)} versions, the best may be luck: {' and '.join(reasons)}. Test it on another period."

    def to_pandas(self) -> Any:
        rows = [
            {
                **choice,
                "net_pnl": r.net_pnl,
                "fees": r.fees,
                "trades": r.trade_count,
                "win_rate_pct": r.win_rate_pct,
                "max_drawdown": r.max_drawdown,
            }
            for choice, r in self.runs
        ]
        return import_pandas().DataFrame(rows)
