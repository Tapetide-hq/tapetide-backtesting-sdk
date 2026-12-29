"""Longer tests: cut a period into runs Tapetide accepts, and join their results."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

from .result import Result


def split_period(start: str, end: str, weekdays_per_run: int) -> list[tuple[str, str]]:
    """Consecutive periods of at most this many weekdays."""
    parts, first, count, day = [], date.fromisoformat(start), 0, date.fromisoformat(start)
    last = date.fromisoformat(end)
    while day <= last:
        if day.weekday() < 5:
            if count == weekdays_per_run:
                parts.append((first.isoformat(), (day - timedelta(days=1)).isoformat()))
                first, count = day, 0
            count += 1
        day += timedelta(days=1)
    return [*parts, (first.isoformat(), last.isoformat())]


def join(results: Sequence[Result], request: dict[str, Any]) -> Result:
    """One result from consecutive runs. Each run began again with the opening capital."""
    raws = [result._raw for result in results]
    opening = raws[0]["opening_capital"]["paise"]
    sessions, trades, earned = [], [], 0
    for raw in raws:
        sessions += [{**day, "equity_paise": day["equity_paise"] + earned} for day in raw["sessions"]]
        trades += raw["trades"]
        earned += raw["trade_stats"]["reconciliation"]["net_pnl_paise"]
    note = f"This result joins {len(raws)} runs. Each run started again with the opening capital, so sizing did not compound across them."
    still_open = sum(raw["trade_stats"].get("open_at_window_end", {}).get("round_trips", 0) for raw in raws)
    joined = {
        "underlying": raws[0]["underlying"],
        "opening_capital": raws[0]["opening_capital"],
        "disclosure": raws[0]["disclosure"],
        "warnings": [note, *(warning for raw in raws for warning in raw.get("warnings") or [])],
        "coverage": {"derived_lot_symbols": [line for raw in raws for line in raw["coverage"].get("derived_lot_symbols") or []]},
        "costs": {key: sum(raw["costs"][key] for raw in raws) for key in ("fees_paise", "slippage_paise")},
        "trade_stats": {
            "round_trips": {"count": sum(raw["trade_stats"]["round_trips"]["count"] for raw in raws)},
            "open_at_window_end": {"round_trips": still_open},
            "reconciliation": {"net_pnl_paise": earned},
        },
        "sessions": sessions,
        "trades": trades,
    }
    assert joined["sessions"][-1]["equity_paise"] == opening + earned, "joined runs do not add up"
    return Result(joined, request, [run_id for result in results for run_id in result.run_ids])
