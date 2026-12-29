"""Strategies: `intraday(...)`, `positional(...)`, `stock(...)` and `basket(...)`.

Each returns a `Strategy`, which is only a description. Setting names are Tapetide's own,
so anything in its field reference that has no argument here can go in `spec` or `request`.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from typing import Any

from . import _build
from .expressions import Condition

Json = dict[str, Any]


class Strategy:
    """A strategy ready to test. Change settings with `.replace(stop_loss_pct=30)`."""

    def __init__(self, build: Callable[..., Json], settings: Json):
        self._build, self.settings = build, settings
        self._request = build(**settings)

    @classmethod
    def from_request(cls, request: Json) -> Strategy:
        """Use a request in Tapetide's own JSON format, for example one an AI app wrote."""
        return cls(lambda request: copy.deepcopy(request), {"request": request})

    def replace(self, **changes: Any) -> Strategy:
        """A copy with some settings changed. The original stays as it was."""
        if unknown := sorted(set(changes) - set(self.settings)):
            raise ValueError(f"This strategy has no setting called {', '.join(unknown)}. It has: {', '.join(self.settings)}.")
        return Strategy(self._build, {**self.settings, **changes})

    def to_request(self, start: str, end: str) -> Json:
        """The exact JSON sent to Tapetide. Nothing else about the strategy leaves your computer."""
        return {**copy.deepcopy(self._request), "from": str(start), "to": str(end)}

    def __repr__(self) -> str:
        inside = ", ".join(f"{key}={value!r}" for key, value in self.settings.items() if value is not None)
        return f"Strategy({inside})"


def intraday(
    underlying: str,
    legs: Sequence[Json] | None = None,
    *,
    entry: str,
    exit: str | None = None,
    expiry: str = "weekly",
    fill: str = "open",
    timeframe: str | None = None,
    enter_when: Condition | None = None,
    exit_when: Condition | None = None,
    only_when: Condition | None = None,
    entry_until: str | None = None,
    max_entries_per_session: int | None = None,
    stop_loss_pct: float | None = None,
    stop_loss_points: float | None = None,
    target_pct: float | None = None,
    target_points: float | None = None,
    target_rr: float | None = None,
    trail_stop: bool | None = None,
    stop_to_cost: bool | None = None,
    wait_trade_pct: float | None = None,
    reentry_after_stop: int | None = None,
    reentry_strike: str | None = None,
    reentry_at_cost: int | None = None,
    reentry_until: str | None = None,
    max_loss_rupees: float | None = None,
    take_profit_rupees: float | None = None,
    profit_lock: Json | None = None,
    combined_premium: Json | None = None,
    underlying_exit: Json | None = None,
    partial_exit: Sequence[Json] | None = None,
    pyramid: Json | None = None,
    carry: Json | None = None,
    sides: Sequence[Json] | None = None,
    other_sides: str | None = None,
    signal_underlying: str | None = None,
    signal_series: str | None = None,
    weekdays: Sequence[str] | None = None,
    dte_at_most: int | None = None,
    dte_at_least: int | None = None,
    dte_basis: str | None = None,
    events: Sequence[Json] | None = None,
    sizing: Json | None = None,
    slippage: Json | None = None,
    source: str | None = None,
    capital: float | None = None,
    cost_model: str | None = None,
    spec: Json | None = None,
    request: Json | None = None,
) -> Strategy:
    """Enter and leave within the day, on 1-minute prices (or hold overnight with `carry`).

    `entry` and `exit` are IST clock times such as "09:20". `expiry` is "weekly",
    "next_weekly", "monthly" or "next_monthly". `fill="open"` trades at that minute's open;
    `"close"` at its close. `timeframe` is the candle size rules read unless they say otherwise.
    """
    return Strategy(_build.intraday, dict(locals()))


def positional(
    underlying: str,
    legs: Sequence[Json],
    *,
    repeat: str | None = None,
    expiry: str | None = None,
    timeframe: str = "1d",
    enter_when: Condition | None = None,
    exit_when: Condition | None = None,
    only_when: Condition | None = None,
    entry_session: int | None = None,
    weekdays: Sequence[str] | None = None,
    dte_at_most: int | None = None,
    dte_at_least: int | None = None,
    exit_dte: int | None = None,
    dte_basis: str | None = None,
    stop_loss_pct: float | None = None,
    stop_loss_points: float | None = None,
    target_pct: float | None = None,
    target_points: float | None = None,
    trail_stop: bool | None = None,
    combined_premium: Json | None = None,
    mtm: Json | None = None,
    events: Sequence[Json] | None = None,
    slippage: Json | None = None,
    capital: float | None = None,
    cost_model: str | None = None,
    spec: Json | None = None,
    request: Json | None = None,
) -> Strategy:
    """Hold for days, on daily prices.

    `repeat="weekly"` or `"monthly"` runs it again on every expiry in the period;
    `expiry="2026-10-27"` pins one. `exit_dte` closes when that many days are left.
    """
    return Strategy(_build.positional, dict(locals()))


def stock(
    symbol: str,
    leg: Json,
    *,
    timeframe: str = "1d",
    enter_when: Condition | None = None,
    exit_when: Condition | None = None,
    stop_loss_pct: float | None = None,
    target_pct: float | None = None,
    slippage_pct: float | None = None,
    capital: float = 1_000_000,
    spec: Json | None = None,
    request: Json | None = None,
) -> Strategy:
    """Buy one NSE stock or ETF on daily prices. Decided on the close, filled at the next open."""
    return Strategy(_build.stock, dict(locals()))


def basket(
    stocks: Sequence[str] | Json | None = None,
    *,
    index: str | None = None,
    rebalance: str = "monthly",
    weighting: str | None = None,
    timeframe: str = "1d",
    enter_when: Condition | None = None,
    exit_when: Condition | None = None,
    market_when: Condition | None = None,
    market_underlying: str | None = None,
    conditions_on: str | None = None,
    stop_loss_pct: float | None = None,
    target_pct: float | None = None,
    slippage_pct: float | None = None,
    capital: float = 1_000_000,
    spec: Json | None = None,
    request: Json | None = None,
) -> Strategy:
    """Hold several stocks: a list of names, `{"TCS": 60, "INFY": 40}` weights, or an index's members."""
    return Strategy(_build.basket, dict(locals()))


def side(
    name: str,
    legs: Sequence[Json],
    *,
    enter_when: Condition | None = None,
    premium_when: Json | None = None,
    exit_when: Condition | None = None,
    underlying_exit: Json | None = None,
) -> Json:
    """One of several alternative entries for `intraday(sides=[...])`: whichever triggers first opens."""
    return {"name": name, "legs": list(legs), "entry_when": enter_when, "premium_when": premium_when,
            "exit_when": exit_when, "underlying_exit": underlying_exit}  # fmt: skip
