import json

import pytest
from cases import RECENT, STRADDLE
from server import ok, refused, result

from tapetide_backtesting_sdk import (
    AuthenticationError,
    BacktestClient,
    ConnectionFailed,
    DailyLimitReached,
    InvalidStrategy,
    PlanRequired,
    Result,
    RunFailed,
    RunNotFound,
    ServerBusy,
    intraday,
)  # fmt: skip

STRATEGY = intraday("NIFTY", STRADDLE, entry="09:20", exit="15:15", stop_loss_pct=25)
TOO_LONG = {
    "ok": False,
    "diagnostics": [{"severity": "error", "message": "split a longer test into consecutive runs of at most 5 sessions each"}],
}


def test_run_waits_and_returns_the_servers_figures(client):
    result = client.run(STRATEGY, *RECENT)
    assert (result.net_pnl, result.fees, result.trade_count) == (680.0, 120.0, 3)
    assert result.run_ids == ["run_1"]


def test_the_token_is_sent_only_as_a_header(client, server):
    client.run(STRATEGY, *RECENT)
    assert all(headers["Authorization"] == "Bearer secret-token" for headers in server.headers)
    assert "secret-token" not in json.dumps(server.calls)


def test_a_dropped_answer_is_asked_again_with_the_same_key(client, server):
    server.answer("run", (502, b"bad gateway"), ok({"run_id": "run_1"}))
    client.submit(STRATEGY, *RECENT)
    keys = [arguments["idempotency_key"] for tool, arguments in server.calls if tool == "run"]
    assert len(keys) == 2 and keys[0] == keys[1]


def test_two_runs_have_different_keys(client, server):
    client.submit(STRATEGY, *RECENT)
    client.submit(STRATEGY, *RECENT)
    assert len({arguments["idempotency_key"] for _, arguments in server.calls}) == 2


def test_a_redirect_is_never_followed(client, server):
    server.answer("validate", (302, b""))
    with pytest.raises(ConnectionFailed):
        client.check(STRATEGY, *RECENT)


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        ((401, {"error": "unauthorized"}), AuthenticationError),
        ((429, {"error": "rate_limited"}), ServerBusy),
        (refused("This Tapetide server is available on paid plans only"), PlanRequired),
        (refused("backtest history limit: on this plan a backtest can start on 2025-01-01 or later."), PlanRequired),
        (
            refused(
                "The Free plan includes 300 tool calls a day here, and they are used up. The count starts again at midnight IST."
            ),
            DailyLimitReached,
        ),
        (refused("daily backtest run limit reached (x). This account may start 20 backtests a day"), DailyLimitReached),
        (refused("mcp: engine busy: retry_after_seconds=5"), ServerBusy),
        (refused("mcp: tenant parallel-run limit reached"), ServerBusy),
        (refused("Tapetide is temporarily unavailable. Please try again in a moment."), ConnectionFailed),
        (refused('unknown field "x"'), InvalidStrategy),
    ],
)
def test_each_refusal_has_its_own_error(client, server, reply, error):
    server.answer("run", reply)
    with pytest.raises(error):
        client.submit(STRATEGY, *RECENT)


def test_the_daily_limit_says_when_it_resets(client, server):
    server.answer("run", refused("daily backtest run limit reached. resets_at=2026-12-27T18:30:00Z"))
    with pytest.raises(DailyLimitReached) as caught:
        client.submit(STRATEGY, *RECENT)
    assert caught.value.resets_at == "2026-12-27T18:30:00Z"


def test_a_failed_run_says_why(client, server):
    server.answer("status", ok({"state": "FAILED", "failure_reason": "no bars"}))
    with pytest.raises(RunFailed, match="no bars"):
        client.run(STRATEGY, *RECENT)


def test_an_expired_run_is_not_found(client, server):
    server.answer("status", refused("run not found. It may never have existed"))
    with pytest.raises(RunNotFound):
        client.get_run("run_old").wait()


def test_a_long_period_is_split_and_joined(client, server):
    server.answer("validate", ok(TOO_LONG), ok({"ok": True, "diagnostics": None}))
    server.answer("status", ok({"state": "SUCCEEDED"}))
    server.answer("result", ok(result([1000, -500])), ok(result([300], start_day=12)))
    joined = client.run(STRATEGY, *RECENT, split=True)
    sent = [(a["from"], a["to"]) for tool, a in server.calls if tool == "run"]
    assert sent == [("2026-10-05", "2026-10-11"), ("2026-10-12", "2026-10-16")]
    assert (joined.net_pnl, joined.trade_count, joined.fees) == (680.0, 3, 120.0)
    assert joined.daily[-1]["equity"] == 100_680.0
    assert joined.trades.stats.net_pnl == 680.0
    assert "joins 2 runs" in joined.caveats[0]


def test_a_sweep_checks_every_version_before_it_runs_any(client, server):
    server.answer(
        "validate",
        ok({"ok": True, "diagnostics": None}),
        ok({"ok": False, "diagnostics": [{"severity": "error", "message": "bad"}]}),
    )
    with pytest.raises(InvalidStrategy, match="'stop_loss_pct': 30"):
        client.sweep(STRATEGY, *RECENT, grid={"stop_loss_pct": [20, 30]})
    assert not [tool for tool, _ in server.calls if tool == "run"]


def test_a_sweep_ranks_and_warns(client, server):
    server.answer("status", ok({"state": "SUCCEEDED"}))
    server.answer("result", ok(result([100])), ok(result([900])))
    sweep = client.sweep(STRATEGY, *RECENT, grid={"stop_loss_pct": [20, 30]})
    assert sweep.ranked()[0][0] == {"stop_loss_pct": 30}
    assert "may be luck" in sweep.warning and "only 1 trades" in sweep.warning
    assert list(sweep.to_pandas()["net_pnl"]) == [60.0, 860.0]


def test_a_big_sweep_is_refused_first(client, server):
    with pytest.raises(InvalidStrategy, match="needs 12 backtests"):
        client.sweep(STRATEGY, *RECENT, grid={"stop_loss_pct": [1, 2, 3, 4], "target_pct": [1, 2, 3]})
    assert server.calls == []


def test_a_huge_sweep_is_refused_before_it_is_built(client):
    with pytest.raises(InvalidStrategy, match="needs 1000000000000 backtests"):
        client.sweep(STRATEGY, *RECENT, grid={f"setting_{n}": range(100) for n in range(6)})


def test_saved_results_load_again_without_market_figures(client, tmp_path):
    result = client.run(STRATEGY, *RECENT)
    result.save(tmp_path / "run.json")
    text = (tmp_path / "run.json").read_text()
    assert not any(word in text for word in ("volume", "open_interest", '"iv"', "forward", "secret-token"))
    again = Result.load(tmp_path / "run.json")
    assert again.net_pnl == result.net_pnl and again.trades.stats == result.trades.stats


def test_a_missing_token_says_where_to_get_one(monkeypatch):
    monkeypatch.delenv("TAPETIDE_TOKEN", raising=False)
    with pytest.raises(AuthenticationError, match="settings/tokens"):
        BacktestClient()


def test_the_token_is_never_sent_without_encryption():
    with pytest.raises(ValueError, match="https"):
        BacktestClient("x", base_url="http://example.com")


def test_a_lost_connection_while_waiting_does_not_lose_the_run(client, server):
    server.answer("status", *[(502, b"")] * 9, ok({"state": "RUNNING"}), ok({"state": "SUCCEEDED"}))
    server.answer("result", *[(502, b"")] * 5, ok(result([1000, -500, 300])))
    assert client.run(STRATEGY, *RECENT).net_pnl == 680.0
    assert len([tool for tool, _ in server.calls if tool == "run"]) == 1


def test_giving_up_names_the_run_to_pick_up(client, server):
    server.answer("status", (502, b""))
    with pytest.raises(ConnectionFailed, match="get_run") as caught:
        client.run(STRATEGY, *RECENT, timeout=0)
    assert caught.value.run_id == "run_1"


def test_results_already_paid_for_travel_with_the_error(client, server):
    server.answer("run", ok({"run_id": "run_1"}), refused("daily backtest run limit reached"))
    with pytest.raises(DailyLimitReached) as caught:
        client.sweep(STRATEGY, *RECENT, grid={"stop_loss_pct": [20, 30]})
    assert [done.net_pnl for done in caught.value.finished] == [680.0]


def test_a_period_that_is_wrong_in_two_ways_is_not_split(client, server):
    wrong = {"ok": False, "diagnostics": [*TOO_LONG["diagnostics"], {"severity": "error", "message": "ends after the data"}]}
    server.answer("validate", ok(wrong))
    server.answer("run", refused("ends after the data"))
    with pytest.raises(InvalidStrategy):
        client.run(STRATEGY, *RECENT, split=True)
    assert len([tool for tool, _ in server.calls if tool == "run"]) == 1


def test_an_error_that_is_only_a_word_is_understood(client, server):
    server.answer("run", (503, {"error": "unavailable"}), ok({"run_id": "run_1"}))
    assert client.submit(STRATEGY, *RECENT).id == "run_1"


def test_a_misspelt_sweep_setting_costs_nothing(client, server):
    with pytest.raises(ValueError, match="no setting called stop_loss"):
        client.sweep(STRATEGY, *RECENT, grid={"stop_loss": [20, 30]})
    assert server.calls == []
