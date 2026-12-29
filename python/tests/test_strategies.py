import json
from pathlib import Path

import pytest
from cases import CASES, RECENT, STRADDLE

from tapetide_backtesting_sdk import InvalidStrategy, Strategy, basket, buy, captured, ema, intraday, price, rsi, sell

SHARED = json.loads((Path(__file__).parents[2] / "fixtures" / "requests.json").read_text())


def test_every_case_is_in_the_shared_file():
    assert set(SHARED) == set(CASES)


@pytest.mark.parametrize("name", CASES)
def test_requests_match_the_shared_file(name):
    strategy, period = CASES[name]
    assert json.loads(json.dumps(strategy.to_request(*period))) == SHARED[name]


def test_replace_leaves_the_original_alone():
    first = intraday("NIFTY", STRADDLE, entry="09:20", stop_loss_pct=25)
    second = first.replace(stop_loss_pct=40)
    assert first.to_request(*RECENT)["spec"]["bar"]["stop_loss_pct"] == 25
    assert second.to_request(*RECENT)["spec"]["bar"]["stop_loss_pct"] == 40


def test_spec_reaches_settings_the_sdk_has_no_name_for():
    request = intraday(
        "NIFTY", STRADDLE, entry="09:20", spec={"bar": {"new_rule": 1}}, request={"capital_basis": "exchange_margin"}
    )
    built = request.to_request(*RECENT)
    assert built["spec"]["bar"]["new_rule"] == 1 and built["spec"]["bar"]["entry_at_or_after"] == "09:20"
    assert built["capital_basis"] == "exchange_margin"


def test_a_ready_made_request_passes_through():
    assert Strategy.from_request({"underlying": "NIFTY"}).to_request("a", "b") == {"underlying": "NIFTY", "from": "a", "to": "b"}


def test_a_rule_without_a_candle_size_is_refused():
    with pytest.raises(InvalidStrategy, match="timeframe"):
        intraday("NIFTY", [buy.call()], entry="09:20", enter_when=ema(9) > 1)


@pytest.mark.parametrize(("strike", "sent"), [
    ("ATM", {"moneyness": 0}), ("OTM2", {"moneyness": 2}), ("itm1", {"moneyness": -1}), ("ATM+3", None), ("OTM", None),
    ("1.5%", {"offset_pct_of_spot": 1.5}), (25000, {"absolute": 25000}), ("near", None),
])  # fmt: skip
def test_strikes(strike, sent):
    if sent is None:
        with pytest.raises(ValueError, match="Unknown strike"):
            sell.call(strike)
    else:
        assert sell.call(strike)["strike"] == sent


@pytest.mark.parametrize("mistake", [
    lambda: (rsi(14) < 30) and (price.close > 1),
    lambda: 20 < rsi(14) < 30,
    lambda: price.close == 5,
    lambda: (rsi(14) < 30) & True,
    lambda: rsi(14) > "30",
    lambda: rsi(True) > True,
    lambda: (price.close + 1).ago(2),
])  # fmt: skip
def test_mistakes_that_would_silently_change_a_rule_are_refused(mistake):
    with pytest.raises(TypeError):
        mistake()


@pytest.mark.parametrize("mistake", [
    lambda: captured("high"),
    lambda: captured("high", at="09:30", entry_bar=True),
    lambda: basket(["TCS"], index="NIFTY 50"),
    lambda: intraday("NIFTY", entry="09:20"),
    lambda: intraday("NIFTY", STRADDLE, entry="09:20", fill="middle"),
    lambda: buy.shares(),
])  # fmt: skip
def test_unclear_requests_are_refused(mistake):
    with pytest.raises(ValueError):
        mistake()


def test_a_candle_size_reaches_everything_inside_arithmetic():
    both = (ema(20) + price.close.on("1m")).on("15m").to_dict("5m")
    assert [part["timeframe"] for part in both["add"]] == ["15m", "1m"]
