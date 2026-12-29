from itertools import pairwise

import pytest
from server import result as finished

from tapetide_backtesting_sdk import Result
from tapetide_backtesting_sdk.analysis import max_drawdown
from tapetide_backtesting_sdk.periods import split_period
from tapetide_backtesting_sdk.trades import pair


@pytest.fixture
def result():
    return Result(finished([1000, -500, 300]), {"underlying": "NIFTY", "from": "a", "to": "b"}, ["run_1"])


def order(kind, qty, cash, *, contract="NIFTY|2026-10-27|0.00|XX", date="2026-10-05", price=10, **more):
    return {"kind": kind, "qty": qty, "cash": str(cash), "contract": contract, "date": date, "price": str(price), **more}


def fee(cash):
    return {"kind": "fee", "qty": 0, "cash": str(cash), "date": "2026-10-05"}


def test_trades_add_up_to_the_servers_total(result):
    assert result.trades.stats.net_pnl == result.net_pnl == 680.0
    assert [trade.pnl for trade in result.trades] == [960.0, -540.0, 260.0]


def test_a_trade_describes_itself(result):
    trade = result.trades[0]
    assert (trade.symbol, trade.kind, trade.strike, trade.side, trade.quantity) == ("NIFTY", "call", 22600.0, "sell", 65)
    assert (trade.weekday, trade.month, trade.days_to_expiry) == ("Mon", "2026-10", 8)
    assert (trade.entry_time, trade.exit_time, trade.exit_reason, trade.fees) == ("09:20", "15:15", "clock_exit", 40.0)
    assert (trade.best_pnl, trade.worst_pnl) == (1.0, -2.0)


def test_filter_group_and_adjust(result):
    trades = result.trades
    assert len(trades.filter(lambda t: t.pnl > 0)) == 2
    assert trades.group_by("weekday")["Tue"].stats.net_pnl == -540.0
    assert set(trades.group_by(lambda t: t.pnl > 0)) == {True, False}
    assert trades.adjust(lambda t: -t.quantity).stats.net_pnl == 680.0 - 3 * 65
    assert result.net_pnl == 680.0
    with pytest.raises(ValueError, match="Unknown group"):
        trades.group_by("moon")


def test_undefined_figures_are_none_not_zero(result):
    nothing = result.trades.filter(lambda t: False).stats
    assert nothing.trades == 0 and nothing.win_rate_pct is None and nothing.profit_factor is None


def test_partial_exits_are_one_trade_and_open_positions_are_none():
    rows = [
        order("open", 2, -20, price=10), fee(-1),
        order("close", -1, 15, price=15, reason="partial_exit"), fee(-1),
        order("close", -1, 5, price=5, reason="stop"), fee(-1),
        order("open", 1, -10, date="2026-10-06"), fee(-1),
    ]  # fmt: skip
    (trade,) = pair(rows)
    assert (trade.kind, trade.side, trade.quantity, trade.pnl, trade.fees) == ("future", "buy", 2, -3.0, 3.0)
    assert (trade.entry_price, trade.exit_price, trade.exit_reason) == (10.0, 10.0, "stop")


def test_shares_have_no_expiry():
    contract = "TCS|0001-01-01|0.00|EQ"
    (trade,) = pair([order("open", 1, -10, contract=contract), order("close", -1, 12, contract=contract)])
    assert (trade.symbol, trade.kind, trade.expiry, trade.strike, trade.days_to_expiry) == ("TCS", "equity", None, None, None)


def test_drawdown_counts_a_fall_from_the_start():
    assert max_drawdown([-100, 50, 200, -300, 10]) == 300.0
    assert max_drawdown([-100]) == 100.0
    assert max_drawdown([]) == 0.0


def test_tables(result):
    assert list(result.to_pandas()["pnl"]) == [960.0, -540.0, 260.0]
    assert result.trades.to_pandas()["pnl"].sum() == 680.0
    assert result.trades.filter(lambda t: False).to_pandas().empty


def test_caveats_always_travel_with_the_result(result):
    assert "do not predict future results" in result.caveats[-1] and "note" in result.caveats


@pytest.mark.parametrize("limit", [1, 5, 7, 400])
def test_split_periods_cover_every_day_once(limit):
    from datetime import date, timedelta

    parts = split_period("2026-01-03", "2026-12-27", limit)
    assert parts[0][0] == "2026-01-03" and parts[-1][1] == "2026-12-27"
    for (_, end), (start, _) in pairwise(parts):
        assert date.fromisoformat(start) - date.fromisoformat(end) == timedelta(days=1)
    for start, end in parts:
        first, days = date.fromisoformat(start), (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
        assert sum((first + timedelta(days=n)).weekday() < 5 for n in range(days)) <= limit


def test_a_joined_run_does_not_pair_trades_across_runs():
    deposit = {"kind": "deposit", "qty": 0, "cash": "0", "date": "2026-10-05"}
    rows = [deposit, order("open", 1, -10), deposit, order("open", 1, -20), order("close", -1, 25)]
    assert [trade.pnl for trade in pair(rows)] == [5.0]
