"""Round trips, paired from Tapetide's list of the strategy's own orders."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

# What the SDK keeps of an order: the strategy's own trading. Any other field is dropped.
ORDER_FIELDS = (
    "seq", "date", "at", "kind", "contract", "lots", "qty", "price", "cash", "slippage", "reason", "note",
    "max_favourable_paise", "max_adverse_paise",
)  # fmt: skip


@dataclass(frozen=True)
class Trade:
    """One contract, from flat to a position and back to flat. `pnl` is after fees."""

    contract: str
    symbol: str
    kind: str  # "call", "put", "future" or "equity"
    strike: float | None
    expiry: str | None
    side: str  # "buy" or "sell"
    quantity: int
    entry_date: str
    entry_time: str | None
    entry_price: float
    exit_date: str
    exit_time: str | None
    exit_price: float
    exit_reason: str
    pnl: float
    fees: float
    best_pnl: float | None  # the best and worst P&L while open, before fees; intraday runs only
    worst_pnl: float | None

    @property
    def weekday(self) -> str:
        return date.fromisoformat(self.entry_date).strftime("%a")

    @property
    def month(self) -> str:
        return self.exit_date[:7]

    @property
    def days_to_expiry(self) -> int | None:
        if self.expiry is None:
            return None
        return (date.fromisoformat(self.expiry) - date.fromisoformat(self.entry_date)).days


def own_orders(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: row[key] for key in ORDER_FIELDS if key in row} for row in rows]


def pair(rows: list[dict[str, Any]]) -> list[Trade]:
    """Pair orders into round trips. A position still open at the end is not a trade yet."""
    open_rows: dict[str, list[dict[str, Any]]] = {}
    fees: dict[str, int] = {}
    held: dict[str, int] = {}
    last: str | None = None
    done: list[Trade] = []
    closing: tuple[str, list[dict[str, Any]]] | None = None

    def finish() -> None:
        nonlocal closing
        if closing is not None:
            contract, orders = closing
            done.append(_trade(contract, orders, fees.pop(contract, 0)))
            closing = None

    for row in rows:
        if row["kind"] == "fee":
            if last is not None:
                fees[last] = fees.get(last, 0) + _paise(row["cash"])
            continue
        finish()  # the fee rows of a closing order come after it, so it is finished on the next order
        if row["kind"] == "deposit":  # a new run begins: nothing is carried over from the one before
            open_rows, fees, held = {}, {}, {}
        contract = row.get("contract")
        if contract is None:
            last = None
            continue
        last = contract
        open_rows.setdefault(contract, []).append(row)
        held[contract] = held.get(contract, 0) + row["qty"]
        if held[contract] == 0:
            closing = (contract, open_rows.pop(contract))
    finish()
    return done


def _trade(contract: str, rows: list[dict[str, Any]], fees: int) -> Trade:
    first, last = rows[0], rows[-1]
    opening_sign = 1 if first["qty"] > 0 else -1
    opened = [row for row in rows if row["qty"] * opening_sign > 0]
    closed = [row for row in rows if row["qty"] * opening_sign < 0]
    symbol, expiry, strike, kind = _parts(contract)
    return Trade(
        contract=contract,
        symbol=symbol,
        kind=kind,
        strike=strike,
        expiry=expiry,
        side="buy" if opening_sign > 0 else "sell",
        quantity=sum(abs(row["qty"]) for row in opened),
        entry_date=first["date"],
        entry_time=first.get("at"),
        entry_price=_average(opened),
        exit_date=last["date"],
        exit_time=last.get("at"),
        exit_price=_average(closed),
        exit_reason=last.get("reason") or last["kind"],
        pnl=(sum(_paise(row["cash"]) for row in rows) + fees) / 100,
        fees=-fees / 100,
        best_pnl=_extreme(closed, "max_favourable_paise", max),
        worst_pnl=_extreme(closed, "max_adverse_paise", min),
    )


def _parts(contract: str) -> tuple[str, str | None, float | None, str]:
    pieces = contract.split("|")
    if len(pieces) == 4 and pieces[3] in ("CE", "PE"):
        return pieces[0], pieces[1], float(pieces[2]), "call" if pieces[3] == "CE" else "put"
    if pieces[-1] == "XX":
        return pieces[0], pieces[1], None, "future"
    return pieces[0], None, None, "equity"


def _average(rows: list[dict[str, Any]]) -> float:
    quantity = sum(abs(row["qty"]) for row in rows)
    total = sum(float(row["price"]) * abs(row["qty"]) for row in rows)
    return round(total / quantity, 4) if quantity else 0.0


def _extreme(rows: list[dict[str, Any]], field: str, choose: Any) -> float | None:
    values = [row[field] for row in rows if field in row]
    return choose(values) / 100 if values else None


def _paise(rupees: str) -> int:
    return round(float(rupees) * 100)
