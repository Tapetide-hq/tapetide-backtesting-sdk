"""Against the real server. Run by hand: `pytest -m live`. Checks are free; one test uses a run."""

import pytest
from cases import CASES, RECENT

from tapetide_backtesting_sdk import BacktestClient, DailyLimitReached, InvalidStrategy, buy, indicator, intraday

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def client():
    return BacktestClient(telemetry=False)


@pytest.mark.parametrize("name", CASES)
def test_the_server_accepts_every_kind_of_strategy(client, name):
    strategy, period = CASES[name]
    check = client.check(strategy, *period)
    assert check.ok, check.problems


def test_an_unknown_indicator_is_refused_with_the_reason(client):
    strategy = intraday("NIFTY", [buy.call()], entry="09:30", timeframe="5m", enter_when=indicator("ichimoku") > 1)
    with pytest.raises(InvalidStrategy, match="use one of"):
        client.submit(strategy, *RECENT)


def test_a_run_adds_up(client):
    strategy, _ = CASES["straddle"]
    result = client.run(strategy, *RECENT)
    assert result.trades.stats.net_pnl == pytest.approx(result.net_pnl)
    assert len(result.trades) == result.trade_count
    assert sum(day["pnl"] for day in result.daily) == pytest.approx(result.net_pnl)
    assert DailyLimitReached  # imported so the public name is checked too
