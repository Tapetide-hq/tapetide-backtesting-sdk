"""Names of the features a request uses, for usage reports. Names only, never values."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from ._build import INDICES

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_WORDS = {"indicator", "level", "pattern", "op", "position", "captured", "price"}
_FREE_TEXT = {"name", "label"}


def describe(request: dict[str, Any]) -> dict[str, Any]:
    """What a usage report says about a strategy."""
    underlying = str(request.get("underlying", ""))
    return {
        "features": sorted(_walk(request.get("spec") or {}, "")),
        "instrument": _safe(str(request.get("instrument", "OPTIDX")).lower()),
        "granularity": _safe(str(request.get("granularity", "daily"))),
        "underlying": underlying if underlying in INDICES else "stock_or_basket",
        "legs": len((request.get("spec") or {}).get("legs") or []),
        "period": _period(request),
    }


def _walk(node: Any, path: str) -> set[str]:
    found: set[str] = set()
    if isinstance(node, list):
        return set().union(*(_walk(item, path) for item in node)) if node else found
    if not isinstance(node, dict):
        return found
    for key, value in node.items():
        if key in _FREE_TEXT:
            continue
        name = _safe(key)
        if key in _WORDS and isinstance(value, str):
            found.add(f"{name}:{_safe(value)}")
        elif key == "timeframe":
            found.add(f"timeframe:{value if re.fullmatch(r'[0-9]{1,3}[a-zA-Z]', str(value)) else 'other'}")
        elif isinstance(value, (dict, list)):
            found.add(f"{path}{name}")
            found |= _walk(value, "" if key in ("entry_when", "exit_when", "when", "session_when") else f"{path}{name}.")
        else:
            found.add(f"{path}{name}")
    return found


def _safe(word: str) -> str:
    return word if _NAME.match(word) else "other"


def _period(request: dict[str, Any]) -> str:
    try:
        days = (date.fromisoformat(request["to"]) - date.fromisoformat(request["from"])).days
    except (KeyError, ValueError, TypeError):
        return "unknown"
    for limit, word in ((31, "up to 1 month"), (184, "up to 6 months"), (366, "up to 1 year"), (1096, "up to 3 years")):
        if days <= limit:
            return word
    return "over 3 years"
