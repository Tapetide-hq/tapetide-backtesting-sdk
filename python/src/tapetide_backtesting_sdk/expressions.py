"""Trading rules written as Python: `ema(9).crosses_above(ema(21)) & (rsi(14) < 70)`.

An expression describes a rule and reads no price itself. The backtest decides it bar by bar,
without looking ahead.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Union

Number = Union[int, float]  # noqa: UP007


class MissingTimeframe(ValueError):
    """An operand has no candle size and the strategy gave no default."""


@dataclass(frozen=True, eq=False)
class Operand:
    """A value a rule can read: a price, an indicator, a level, or arithmetic on them."""

    node: dict[str, Any]
    timeframe: str | None = None
    needs_timeframe: bool = False
    args: tuple[Operand, ...] = ()
    condition: Condition | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def on(self, timeframe: str) -> Operand:
        """Read this on another candle size, such as `"15m"` or `"1d"`."""
        return replace(self, timeframe=timeframe)

    def ago(self, bars: int) -> Operand:
        """The value `bars` completed candles earlier."""
        return self._with(bars_ago=bars)

    def of(self, source: str) -> Operand:
        """Read an option's premium instead of the underlying: `"leg_1"` or `"combined_premium"`."""
        return self._with(of=source)

    def shift_pct(self, percent: Number) -> Operand:
        """This value moved by a percent: `level.prev_day_high.shift_pct(0.2)`."""
        return self._with(offset_pct=percent)

    def shift_points(self, points: Number) -> Operand:
        """This value moved by a number of points."""
        return self._with(offset_points=points)

    def crosses_above(self, other: Operand | Number) -> Condition:
        return _compare(self, "crosses_above", other)

    def crosses_below(self, other: Operand | Number) -> Condition:
        return _compare(self, "crosses_below", other)

    def __gt__(self, other: Operand | Number) -> Condition:
        return _compare(self, "gt", other)

    def __ge__(self, other: Operand | Number) -> Condition:
        return _compare(self, "gte", other)

    def __lt__(self, other: Operand | Number) -> Condition:
        return _compare(self, "lt", other)

    def __le__(self, other: Operand | Number) -> Condition:
        return _compare(self, "lte", other)

    def __eq__(self, other: object) -> bool:
        raise TypeError("Prices are almost never exactly equal. Use >, >=, <, <= or crosses_above().")

    __hash__ = object.__hash__

    def __add__(self, other: Operand | Number) -> Operand:
        return _arithmetic("add", self, other)

    def __radd__(self, other: Number) -> Operand:
        return _arithmetic("add", self, other)

    def __sub__(self, other: Operand | Number) -> Operand:
        return _arithmetic("sub", self, other)

    def __rsub__(self, other: Number) -> Operand:
        return _arithmetic("sub", other, self)

    def __mul__(self, other: Number) -> Operand:
        return _arithmetic("mul", self, other)

    __rmul__ = __mul__

    def __truediv__(self, other: Operand | Number) -> Operand:
        return _arithmetic("ratio", self, other)

    def __abs__(self) -> Operand:
        return Operand({"abs": None}, args=(self,))

    def to_dict(self, timeframe: str | None = None) -> dict[str, Any]:
        """The JSON Tapetide reads. `timeframe` fills in operands that did not name one."""
        if self.args:
            values = [arg.to_dict(self.timeframe or timeframe) for arg in self.args]
            name = next(iter(self.node))
            return {name: values[0] if name == "abs" else values}
        out = dict(self.node)
        if self.needs_timeframe:
            chosen = self.timeframe or timeframe
            if chosen is None:
                raise MissingTimeframe(
                    'Say which candles to read: pass timeframe="5m" to the strategy, or use .on("5m") on this rule.'
                )
            out["timeframe"] = chosen
        if self.condition is not None:
            selector = next(key for key in ("when_first", "when_last") if key in out)
            out[selector] = self.condition.to_dict(timeframe)
        return {**out, **self.extra}

    def _with(self, **extra: Any) -> Operand:
        if self.args:
            raise TypeError("Apply this to the price or indicator itself, not to the result of arithmetic.")
        return replace(self, extra={**self.extra, **extra})


@dataclass(frozen=True, eq=False)
class Condition:
    """A rule that is true or false on a completed candle. Combine with `&`, `|` and `~`."""

    node: dict[str, Any]
    left: Operand | None = None
    right: Operand | None = None
    parts: tuple[Condition, ...] = ()

    def __and__(self, other: Condition) -> Condition:
        return _combine("all", self, other)

    def __or__(self, other: Condition) -> Condition:
        return _combine("any", self, other)

    def __invert__(self) -> Condition:
        return Condition({"not": None}, parts=(self,))

    def __bool__(self) -> bool:
        raise TypeError("Join rules with & and | (not `and` / `or`), use ~ for not, and put each rule in brackets.")

    def to_dict(self, timeframe: str | None = None) -> dict[str, Any]:
        if self.parts:
            name = next(iter(self.node))
            parts = [part.to_dict(timeframe) for part in self.parts]
            return {name: parts[0] if name == "not" else parts}
        if self.left is not None and self.right is not None:
            return {"left": self.left.to_dict(timeframe), **self.node, "right": self.right.to_dict(timeframe)}
        out = dict(self.node)
        if out.get("timeframe") is None:
            if timeframe is None:
                raise MissingTimeframe('Say which candles to read: pattern.hammer(timeframe="5m", ...).')
            out["timeframe"] = timeframe
        return out


def operand(value: Operand | Number) -> Operand:
    if isinstance(value, Operand):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Expected a number, a price or an indicator, got {type(value).__name__}.")
    return Operand({"const": value})


def pct_diff(a: Operand, b: Operand | Number) -> Operand:
    """How far `a` is above `b`, in percent: 100 x (a - b) / b."""
    return _arithmetic("pct_diff", a, b)


def _arithmetic(name: str, a: Operand | Number, b: Operand | Number) -> Operand:
    return Operand({name: None}, args=(operand(a), operand(b)))


def _compare(left: Operand, op: str, right: Operand | Number) -> Condition:
    return Condition({"op": op}, left=left, right=operand(right))


def _combine(name: str, a: Condition, b: Condition) -> Condition:
    parts: list[Condition] = []
    for side in (a, b):
        if not isinstance(side, Condition):
            raise TypeError("Put each rule in brackets: (rsi(14) < 30) & (price.close > ema(20)).")
        parts.extend(side.parts if name in side.node else (side,))
    return Condition({name: None}, parts=tuple(parts))
