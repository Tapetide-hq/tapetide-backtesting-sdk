"""Turns strategy settings into the JSON request Tapetide reads."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .errors import InvalidStrategy
from .expressions import MissingTimeframe

INDICES = frozenset({"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "SENSEX", "BANKEX", "SENSEX50"})
_EXPIRY_TAGS = {"weekly": "W1", "next_weekly": "W2", "monthly": "M1", "next_monthly": "M2"}
Json = dict[str, Any]

_BAR_FIELDS = (
    "max_entries_per_session", "stop_loss_pct", "stop_loss_points", "target_pct", "target_points", "target_rr",
    "trail_stop", "stop_to_cost", "wait_trade_pct", "reentry_after_stop", "reentry_strike", "reentry_at_cost",
    "reentry_until", "max_loss_rupees", "take_profit_rupees", "profit_lock", "combined_premium", "underlying_exit",
    "partial_exit", "pyramid", "carry", "other_sides", "signal_underlying", "signal_series",
)  # fmt: skip


def intraday(**s: Any) -> Json:
    if s["fill"] not in ("open", "close"):
        raise ValueError('fill must be "open" or "close".')
    if (s["legs"] is None) == (s["sides"] is None):
        raise ValueError("Give either legs or sides.")
    instrument = _instrument(s["underlying"], _all_legs(s))
    needs_contract = instrument.startswith("FUT") or s["carry"] is not None
    bar = {
        "entry_at_or_after": s["entry"],
        "entry_at_or_before": s["entry_until"],
        "exit_at_or_after": s["exit"],
        "fill": f"bar_{s['fill']}",
        "entry_when": s["enter_when"],
        "exit_when": s["exit_when"],
        **{name: s[name] for name in _BAR_FIELDS},
    }
    spec = {
        "legs": s["legs"],
        "sides": s["sides"],
        "bar": bar,
        "entry": {name: s[name] for name in ("weekdays", "dte_at_most", "dte_at_least")},
        "filters": {"session_when": s["only_when"], "events": s["events"]},
        "dte_basis": s["dte_basis"],
        "sizing": s["sizing"],
        "slippage": s["slippage"],
    }
    top = {
        "underlying": s["underlying"].upper(),
        "instrument": instrument,
        "granularity": "intraday",
        "intraday_expiry": _EXPIRY_TAGS.get(s["expiry"], s["expiry"]),
        "intraday_source": s["source"] or ("contract" if needs_contract else None),
        "opening_capital_rupees": s["capital"],
        "cost_model": s["cost_model"],
    }
    return _finish(top, spec, s)


def positional(**s: Any) -> Json:
    levels = ("stop_loss_pct", "stop_loss_points", "target_pct", "target_points", "trail_stop", "combined_premium", "mtm")
    spec = {
        "legs": s["legs"],
        "entry": {
            "session": s["entry_session"],
            "when": s["enter_when"],
            **{name: s[name] for name in ("weekdays", "dte_at_most", "dte_at_least")},
        },
        "exit": {"when": s["exit_when"], "dte_at_most": s["exit_dte"], **{name: s[name] for name in levels}},
        "filters": {"session_when": s["only_when"], "events": s["events"]},
        "dte_basis": s["dte_basis"],
        "slippage": s["slippage"],
    }
    top = {
        "underlying": s["underlying"].upper(),
        "instrument": _instrument(s["underlying"], s["legs"]),
        "granularity": "daily",
        "expiry": s["expiry"],
        "expiry_series": {"cycle": s["repeat"]},
        "opening_capital_rupees": s["capital"],
        "cost_model": s["cost_model"],
    }
    return _finish(top, spec, s)


def stock(**s: Any) -> Json:
    top = {"underlying": s["symbol"].upper(), "instrument": "EQ", "opening_capital_rupees": s["capital"]}
    return _finish(top, {"legs": [s["leg"]], **_equity_rules(s)}, s)


def basket(**s: Any) -> Json:
    if (s["stocks"] is None) == (s["index"] is None):
        raise ValueError("Give either a list of stocks or an index.")
    stocks = s["stocks"]
    if isinstance(stocks, dict):
        stocks = [{"symbol": symbol.upper(), "weight_pct": weight} for symbol, weight in stocks.items()]
    elif stocks is not None:
        stocks = [{"symbol": symbol.upper()} for symbol in stocks]
    fields = ("index", "rebalance", "weighting", "market_when", "market_underlying", "conditions_on")
    top = {"underlying": "BASKET", "instrument": "EQ", "opening_capital_rupees": s["capital"]}
    return _finish(top, {"basket": {"stocks": stocks, **{name: s[name] for name in fields}}, **_equity_rules(s)}, s)


def _equity_rules(s: Json) -> Json:
    return {
        "entry": {"when": s["enter_when"]},
        "exit": {"when": s["exit_when"], "stop_loss_pct": s["stop_loss_pct"], "target_pct": s["target_pct"]},
        "slippage": {"pct": s["slippage_pct"]},
    }


def _all_legs(s: Json) -> list[Json]:
    return list(s["legs"]) if s["legs"] is not None else [leg for one in s["sides"] for leg in one["legs"]]


def _instrument(underlying: str, legs: Sequence[Json]) -> str:
    family = "FUT" if any(leg["type"] == "future" for leg in legs) else "OPT"
    return family + ("IDX" if underlying.upper() in INDICES else "STK")


def _finish(top: Json, spec: Json, settings: Json) -> Json:
    try:
        built = _plain({**top, "spec": spec}, settings["timeframe"])
    except MissingTimeframe as err:
        raise InvalidStrategy(str(err)) from None
    if settings["spec"]:
        built["spec"] = _merge(built.get("spec", {}), _plain(settings["spec"], settings["timeframe"]))
    return _merge(built, settings["request"] or {})


def _plain(value: Any, timeframe: str | None) -> Any:
    """Rules become JSON; settings nobody gave are left out, so Tapetide's defaults apply."""
    if hasattr(value, "to_dict"):
        return value.to_dict(timeframe)
    if isinstance(value, dict):
        kept = {key: _plain(item, timeframe) for key, item in value.items() if item is not None}
        return {key: item for key, item in kept.items() if item != {}}
    if isinstance(value, (list, tuple)):
        return [_plain(item, timeframe) for item in value]
    return value


def _merge(base: Json, extra: Json) -> Json:
    out = dict(base)
    for key, value in extra.items():
        both = isinstance(value, dict) and isinstance(out.get(key), dict)
        out[key] = _merge(out[key], value) if both else value
    return out
