"""One strategy per group of settings. The live test sends each to the server's free check, and
`fixtures/requests.json` holds the JSON both SDKs must produce for them."""

from tapetide_backtesting_sdk import (
    adx,
    atr,
    basket,
    bollinger,
    buy,
    captured,
    donchian,
    ema,
    indicator,
    intraday,
    level,
    macd,
    pattern,
    pct_diff,
    positional,
    price,
    rsi,
    sell,
    side,
    signal_bar,
    sma,
    stock,
    strike,
    supertrend,
    volume,
    volume_sma,
    vwap,
)  # fmt: skip

STRADDLE = [sell.call("ATM"), sell.put("ATM")]
RECENT = ("2026-10-05", "2026-10-16")
YEAR = ("2025-11-03", "2026-10-30")

CASES = {
    "straddle": (intraday("NIFTY", STRADDLE, entry="09:20", exit="15:15", stop_loss_pct=25), YEAR),
    "exits": (
        intraday(
            "NIFTY", STRADDLE, entry="09:20", entry_until="09:30", exit="15:00", stop_loss_points=30, target_rr=2,
            trail_stop=True, stop_to_cost=True, reentry_after_stop=2, reentry_strike="reselect", reentry_until="13:00",
            max_loss_rupees=5000, take_profit_rupees=8000, weekdays=["mon", "tue"], slippage={"pct": 0.5}, capital=500000,
            profit_lock={"activate_at_rupees": 2000, "lock_rupees": 1000, "trail_step_rupees": 500, "trail_lock_rupees": 250},
        ),
        RECENT,
    ),
    "combined_premium": (
        intraday("NIFTY", STRADDLE, entry="09:20", exit="15:15", fill="close", combined_premium={"stop_pct": 20, "target_pct": 40}),
        RECENT,
    ),
    "reentry_at_cost": (intraday("NIFTY", STRADDLE, entry="09:20", exit="15:15", stop_loss_pct=25, reentry_at_cost=2), RECENT),
    "crossover": (
        intraday(
            "NIFTY", [buy.call("ITM1")], entry="09:30", entry_until="14:00", exit="15:00", timeframe="5m",
            enter_when=ema(9).crosses_above(ema(21)) & (rsi(14) < 70) & (price.close > level.opening_range_high(minutes=15)),
            exit_when=(supertrend(10, 3).direction < 0) | (price.close < signal_bar.low), max_entries_per_session=2,
        ),
        RECENT,
    ),
    "arithmetic": (
        intraday(
            "NIFTY", [buy.put("OTM1")], entry="09:30", exit="15:00", timeframe="15m",
            enter_when=(price.close < ema(20) - 1.5 * atr(14))
            & ~(pct_diff(price.close, level.day_high) > -0.1)
            & (abs(price.close - price.open) > 5)
            & (price.high / price.low > 1),
        ),
        RECENT,
    ),
    "indicators": (
        intraday(
            "NIFTY", [buy.call("ATM")], entry="09:30", exit="15:00", timeframe="5m",
            enter_when=((macd().histogram > 0) & (bollinger().upper > price.close) & (adx().adx > 20))
            | ((donchian(20).upper.ago(1) < price.close) & (sma(20).on("15m") < price.close.shift_pct(0.1))),
        ),
        RECENT,
    ),
    "pattern_and_capture": (
        intraday(
            "NIFTY", [buy.call("ATM")], entry="09:30", exit="15:00", timeframe="5m",
            enter_when=pattern.green() & ~pattern.doji(max_body_pct=10) & (price.close > captured("high", at="09:30")),
            exit_when=price.close < captured("low", entry_bar=True),
        ),
        RECENT,
    ),
    "alert_candle": (
        intraday(
            "NIFTY", [buy.put("ATM")], entry="09:30", exit="15:00", timeframe="5m",
            enter_when=price.close.on("1m") < captured("low", when_last=price.low > ema(5), within_bars=1),
        ),
        RECENT,
    ),
    "premium_rules": (
        intraday(
            "NIFTY", STRADDLE, entry="09:30", exit="15:00", timeframe="1m",
            enter_when=price.close.of("combined_premium").crosses_below(vwap().of("combined_premium")),
        ),
        RECENT,
    ),
    "session_gate": (
        intraday(
            "NIFTY", [sell.call("1.5%"), sell.put("1.5%")], entry="09:20", exit="15:15", stop_loss_pct=50,
            only_when=(level.vix_prev_close > 11) & (level.gap_pct < 1) & (level.near_money("pcr_oi", 10) > 0.5),
            events=[{"skip": "rbi_policy"}, {"skip": "holiday", "days_before": 1}], dte_at_most=2, dte_basis="trading",
        ),
        RECENT,
    ),
    "strikes": (
        intraday(
            "NIFTY",
            [
                sell.call(strike.premium(50)), sell.put(strike.delta(0.2)),
                buy.call(strike.expected_move(1.5, horizon_days=7)), buy.put(strike.percent(2, round="otm")),
            ],
            entry="09:20", exit="15:15",
        ),
        RECENT,
    ),
    "risk_sizing": (
        intraday(
            "NIFTY", [buy.call("ATM")], entry="09:20", exit="15:15", stop_loss_pct=30, capital=1_000_000,
            sizing={"mode": "risk_pct", "value": 1}, partial_exit=[{"fraction": 0.5, "target_rr": 1, "stop_to_cost": True}],
        ),
        RECENT,
    ),
    "sides": (
        intraday(
            "NIFTY", entry="10:16", exit="15:15", timeframe="1m", stop_loss_pct=30,
            sides=[
                side("up", [buy.call("ATM")], enter_when=price.close.crosses_above(level.opening_range_high(60))),
                side("down", [buy.put("ATM")], enter_when=price.close.crosses_below(level.opening_range_low(60))),
            ],
        ),
        RECENT,
    ),
    "index_future": (
        intraday(
            "NIFTY", [buy.future()], entry="09:30", exit="15:15", expiry="monthly", timeframe="5m", stop_loss_points=40,
            enter_when=(price.close > vwap()) & (volume() > volume_sma(20)),
            underlying_exit={"direction": "up", "target": {"points": 100}},
        ),
        RECENT,
    ),
    "overnight": (
        intraday("NIFTY", [buy.call("ATM")], entry="15:15", carry={"exit_at": "09:20"}, expiry="next_weekly"),
        RECENT,
    ),
    "stock_option": (intraday("RELIANCE", STRADDLE, entry="09:30", exit="15:00", expiry="monthly"), RECENT),
    "banknifty_monthly": (intraday("BANKNIFTY", STRADDLE, entry="09:20", exit="15:15", expiry="monthly"), RECENT),
    "weekly_condor": (
        positional(
            "NIFTY", [sell.call("2%"), sell.put("2%"), buy.call("4%"), buy.put("4%")], repeat="weekly",
            dte_at_most=6, exit_dte=1, mtm={"stop_rupees": 5000, "target_rupees": 4000},
        ),
        YEAR,
    ),
    "daily_signal": (
        positional("NIFTY", [buy.call("ATM")], repeat="monthly", enter_when=price.close > sma(50), exit_when=price.close < sma(20)),
        YEAR,
    ),
    "covered_call": (positional("NIFTY", [buy.future(), sell.call("2%")], repeat="monthly"), YEAR),
    "swing_stock": (
        stock("TCS", buy.shares(capital_pct=100), enter_when=ema(20).crosses_above(ema(50)), exit_when=price.close < ema(50), stop_loss_pct=8),
        YEAR,
    ),
    "week_chart_stock": (
        stock("INFY", buy.shares(10), timeframe="1w", enter_when=supertrend(10, 3).direction > 0, exit_when=supertrend(10, 3).direction < 0),
        ("2024-01-01", "2026-10-30"),
    ),
    "weights": (basket({"TCS": 40, "INFY": 30, "RELIANCE": 30}, rebalance="quarterly", slippage_pct=0.1), YEAR),
    "index_members": (
        basket(index="NIFTY BANK", weighting="equal_held", enter_when=price.close > sma(50), exit_when=price.close < sma(50),
               market_when=price.close > ema(100)),
        YEAR,
    ),
    "any_indicator_name": (
        intraday("NIFTY", [buy.call()], entry="09:30", exit="15:00", timeframe="5m", enter_when=indicator("rsi", period=7) > 60),
        RECENT,
    ),
}  # fmt: skip
