"""The words a rule can use: prices, indicators, levels and candle patterns."""

from __future__ import annotations

from typing import Any

from .expressions import Condition, Number, Operand


def indicator(name: str, *, output: str | None = None, **params: Number) -> Operand:
    """Any indicator by name. Tapetide says so if it does not have it."""
    node: dict[str, Any] = {"indicator": name}
    if params:
        node["params"] = params
    if output:
        node["output"] = output
    return Operand(node, needs_timeframe=True)


def sma(period: int) -> Operand:
    return indicator("sma", period=period)


def ema(period: int) -> Operand:
    return indicator("ema", period=period)


def rsi(period: int = 14) -> Operand:
    return indicator("rsi", period=period)


def atr(period: int = 14) -> Operand:
    return indicator("atr", period=period)


def vwap() -> Operand:
    """Session VWAP. Needs traded volume, so it works on futures, stocks and option premiums, not on an index."""
    return indicator("vwap")


def volume() -> Operand:
    return indicator("volume")


def volume_sma(period: int) -> Operand:
    return indicator("volume_sma", period=period)


class _Outputs:
    """An indicator with several lines. Read one by name, for example `macd().signal`."""

    def __init__(self, name: str, outputs: tuple[str, ...], params: dict[str, Number]):
        self._name, self._outputs, self._params = name, outputs, params

    def __getattr__(self, output: str) -> Operand:
        if output.startswith("_") or output not in self._outputs:
            raise AttributeError(f"{self._name} has: {', '.join(self._outputs)}")
        return indicator(self._name, output=output, **self._params)

    def __dir__(self) -> list[str]:
        return list(self._outputs)


def supertrend(period: int = 10, multiplier: float = 3) -> Any:
    """`.value` is the line; `.direction` is above 0 in an uptrend and below 0 in a downtrend."""
    return _Outputs("supertrend", ("value", "direction"), {"period": period, "multiplier": multiplier})


def macd(fast: int = 12, slow: int = 26, signal: int = 9) -> Any:
    """`.macd`, `.signal`, `.histogram`."""
    return _Outputs("macd", ("macd", "signal", "histogram"), {"fast": fast, "slow": slow, "signal": signal})


def bollinger(period: int = 20, stddev: float = 2) -> Any:
    """`.upper`, `.middle`, `.lower`."""
    return _Outputs("bollinger", ("upper", "middle", "lower"), {"period": period, "stddev": stddev})


def donchian(period: int = 20) -> Any:
    """`.upper`, `.middle`, `.lower`."""
    return _Outputs("donchian", ("upper", "middle", "lower"), {"period": period})


def adx(period: int = 14) -> Any:
    """`.adx`, `.plus_di`, `.minus_di`."""
    return _Outputs("adx", ("adx", "plus_di", "minus_di"), {"period": period})


class _Price:
    """The candle of the underlying: `price.close`, `price.open`, `price.high`, `price.low`."""

    open = Operand({"price": "open"}, needs_timeframe=True)
    high = Operand({"price": "high"}, needs_timeframe=True)
    low = Operand({"price": "low"}, needs_timeframe=True)
    close = Operand({"price": "close"}, needs_timeframe=True)


class _Level:
    """Named levels. `level.prev_day_high`, or with a setting: `level.opening_range_high(minutes=15)`.

    Any level Tapetide knows works by name; see the list in the README.
    """

    _MINUTES = frozenset({"opening_range_high", "opening_range_low", "opening_range_pct"})
    _LOOKBACK = frozenset({
        "n_session_high", "n_session_low", "drawdown_pct",
        "vix_rank", "vix_percentile", "iv30_rank", "iv30_percentile",
    })  # fmt: skip

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self._MINUTES:
            return lambda minutes: Operand({"level": name, "minutes": minutes})
        if name in self._LOOKBACK:
            return lambda sessions: Operand({"level": name, "lookback_sessions": sessions})
        return Operand({"level": name})

    def near_money(self, name: str, atm_strikes: int) -> Operand:
        """An open-interest level limited to the strikes near the money: `level.near_money("pcr_oi", 5)`."""
        return Operand({"level": name, "atm_strikes": atm_strikes})


class _Pattern:
    """Candle patterns: `pattern.green()`, `pattern.doji(max_body_pct=10)`."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)

        def build(*, timeframe: str | None = None, **params: Number) -> Condition:
            node: dict[str, Any] = {"pattern": name, "timeframe": timeframe}
            if params:
                node["params"] = params
            return Condition(node)

        return build


class _SignalBar:
    """In exit rules: the candle that triggered the entry, and the underlying's price at entry."""

    high = Operand({"position": "signal_bar_high"})
    low = Operand({"position": "signal_bar_low"})
    entry_price = Operand({"position": "entry_underlying"})


price = _Price()
level = _Level()
pattern = _Pattern()
signal_bar = _SignalBar()


def captured(
    field: str,
    *,
    at: str | None = None,
    when_first: Condition | None = None,
    when_last: Condition | None = None,
    entry_bar: bool = False,
    within_bars: int | None = None,
    hold: str | None = None,
) -> Operand:
    """A price from an earlier candle, held for later: `captured("high", at="14:20")`."""
    chosen = [key for key, value in (("at", at), ("when_first", when_first), ("when_last", when_last)) if value is not None]
    if entry_bar:
        chosen.append("entry_bar")
    if len(chosen) != 1:
        raise ValueError("Give exactly one of at, when_first, when_last or entry_bar.")
    node: dict[str, Any] = {"captured": field, chosen[0]: at if at is not None else (True if entry_bar else None)}
    if within_bars is not None:
        node["within_bars"] = within_bars
    if hold is not None:
        node["hold"] = hold
    condition = when_first if when_first is not None else when_last
    return Operand(node, needs_timeframe=True, condition=condition)
