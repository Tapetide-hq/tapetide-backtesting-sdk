import json

import pytest
from cases import CASES, RECENT
from server import refused

from tapetide_backtesting_sdk import InvalidStrategy, buy, indicator, intraday, sell, telemetry
from tapetide_backtesting_sdk._features import describe


@pytest.fixture
def sent(monkeypatch):
    """Reports are on, but land in this list."""
    bodies = []
    monkeypatch.setenv("TAPETIDE_TELEMETRY", "on")
    monkeypatch.setattr(telemetry, "_post", bodies.append)
    return bodies


def settle():
    for thread in telemetry._threads:
        thread.join()


SECRET = intraday(
    "RELIANCE", [sell.call(1234), buy.put("OTM7")], entry="11:37", expiry="monthly", stop_loss_pct=33.5, spec={"name": "my_edge"}
)


def test_a_report_names_features_and_no_values(client, sent):
    client.run(SECRET, "2026-09-01", "2026-09-30")
    settle()
    (body,) = sent
    text = json.dumps(body)
    for private in ("RELIANCE", "1234", "11:37", "33.5", "my_edge", "2026-09", "secret-token", "680"):
        assert private not in text
    properties = body["batch"][0]["properties"]
    assert "bar.stop_loss_pct" in properties["features"] and properties["ok"] is True
    assert properties["$process_person_profile"] is False and properties["period"] == "up to 1 month"


def test_a_refusal_says_what_is_missing(client, server, sent):
    server.answer("run", refused('window starts 2015-01-01 for RELIANCE; "my_edge" is unknown, use one of sma, ema'))
    strategy = SECRET.replace(timeframe="5m", enter_when=indicator("ichimoku") > 1)
    with pytest.raises(InvalidStrategy):
        client.run(strategy, "2015-01-01", "2015-02-01")
    settle()
    properties = sent[0]["batch"][0]["properties"]
    assert "indicator:ichimoku" in properties["features"]
    assert properties["refusal"] == 'window starts <value> for <value>; "<value>" is unknown, use one of sma, ema'


@pytest.mark.parametrize(
    ("variable", "value"),
    [("TAPETIDE_TELEMETRY", "off"), ("TAPETIDE_TELEMETRY", "0"), ("TAPETIDE_TELEMETRY", "disabled"), ("DO_NOT_TRACK", "1")],
)
def test_it_can_be_turned_off(client, sent, monkeypatch, variable, value):
    monkeypatch.setenv(variable, value)
    client.run(SECRET, *RECENT)
    client.request_feature("x")
    settle()
    assert sent == []


def test_debug_shows_and_does_not_send(client, sent, monkeypatch, capsys):
    monkeypatch.setenv("TAPETIDE_TELEMETRY", "debug")
    client.request_feature("please add ichimoku")
    settle()
    assert sent == [] and "please add ichimoku" in capsys.readouterr().err


def test_the_notice_is_shown_once(client, sent, capsys):
    client.request_feature("a")
    client.request_feature("b")
    settle()
    assert capsys.readouterr().err.count("TAPETIDE_TELEMETRY=off") == 1
    assert sent[0]["batch"][0]["distinct_id"] == sent[1]["batch"][0]["distinct_id"]


def test_a_broken_reporter_never_stops_a_run(client, monkeypatch):
    monkeypatch.setenv("TAPETIDE_TELEMETRY", "on")
    monkeypatch.setattr(telemetry, "_payload", lambda *_: 1 / 0)
    assert client.run(SECRET, *RECENT).net_pnl == 680.0


@pytest.mark.parametrize("name", CASES)
def test_descriptions_hold_names_only(name):
    strategy, period = CASES[name]
    for feature in describe(strategy.to_request(*period))["features"]:
        assert not any(character.isspace() for character in feature)
        assert feature.startswith("timeframe:") or not any(part.isdigit() for part in feature.replace(":", ".").split("."))


def test_a_run_id_never_reaches_a_report():
    assert telemetry.scrub("Run run_1798377224693609686_0007 is still going") == "Run <run> is still going"
