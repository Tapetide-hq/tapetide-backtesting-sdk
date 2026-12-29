"""What to trade: `sell.call("ATM")`, `buy.put("OTM5")`, `sell.call(strike.premium(50))`."""

from __future__ import annotations

import re
from typing import Any, Union

Strike = Union[str, int, float, dict]  # noqa: UP007

_STEPS = re.compile(r"^(ATM|OTM|ITM)[+-]?(\d*)$")
_PERCENT = re.compile(r"^(-?\d+(?:\.\d+)?)%$")


class strike:
    """Ways to pick a strike, beyond "ATM", "OTM2", "ITM1", "1.5%" and an exact number."""

    @staticmethod
    def premium(rupees: float, *, pick: str = "nearest", tolerance_pct: float | None = None, strikes: str | None = None) -> dict:
        """The strike trading near a price. `pick`: "nearest", "at_least" or "at_most"."""
        return {"premium": _given(target=rupees, pick=pick, tolerance_pct=tolerance_pct, strikes=strikes)}

    @staticmethod
    def delta(target: float, *, pick: str = "nearest", tolerance: float | None = None) -> dict:
        return {"delta": _given(target=target, pick=pick, tolerance=tolerance)}

    @staticmethod
    def percent(away: float, *, round: str | None = None) -> dict:
        """Percent out of the money from the spot price."""
        return _given(offset_pct_of_spot=away, round=round)

    @staticmethod
    def expected_move(times: float = 1, *, vol: str = "vix", horizon_days: int | None = None, round: str | None = None) -> dict:
        """So many standard deviations away, from India VIX ("vix") or 30-day implied volatility ("iv30")."""
        return _given(expected_move=_given(k=times, vol=vol, horizon_days=horizon_days), round=round)

    @staticmethod
    def highest_oi(*, strikes: str | None = None) -> dict:
        return {"oi": _given(pick="highest", strikes=strikes)}

    @staticmethod
    def max_pain() -> dict:
        return {"oi": {"pick": "max_pain"}}


class _Side:
    def __init__(self, side: str):
        self._side = side

    def call(self, at: Strike = "ATM", *, lots: int = 1, expiry: dict | None = None, roll: dict | None = None) -> dict[str, Any]:
        return self._option("call", at, lots, expiry, roll)

    def put(self, at: Strike = "ATM", *, lots: int = 1, expiry: dict | None = None, roll: dict | None = None) -> dict[str, Any]:
        return self._option("put", at, lots, expiry, roll)

    def future(self, *, lots: int = 1) -> dict[str, Any]:
        return {"side": self._side, "type": "future", "lots": lots}

    def shares(self, quantity: int | None = None, *, capital_pct: float | None = None) -> dict[str, Any]:
        """Shares of the stock itself: a fixed number, or a percent of the account."""
        if (quantity is None) == (capital_pct is None):
            raise ValueError("Give either a quantity or capital_pct.")
        return {"side": self._side, "type": "equity", **_given(quantity=quantity, capital_pct=capital_pct)}

    def _option(self, kind: str, at: Strike, lots: int, expiry: dict | None, roll: dict | None) -> dict[str, Any]:
        return {"side": self._side, "type": kind, "lots": lots, "strike": _strike(at), **_given(expiry=expiry, roll=roll)}


buy = _Side("buy")
sell = _Side("sell")


def _strike(at: Strike) -> dict[str, Any]:
    if isinstance(at, dict):
        return at
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        return {"absolute": at}
    text = str(at).upper().replace(" ", "")
    if steps := _STEPS.match(text):
        word, count = steps.group(1), int(steps.group(2) or 0)
        if (word == "ATM") == (count == 0):
            return {"moneyness": -count if word == "ITM" else count}
    if percent := _PERCENT.match(text):
        return {"offset_pct_of_spot": float(percent.group(1))}
    raise ValueError(
        f'Unknown strike {at!r}. Use "ATM", "OTM2", "ITM1", "1.5%", an exact strike such as 25000, or strike.premium(50).'
    )


def _given(**values: Any) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}
