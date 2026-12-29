<div align="center">
  <a href="https://tapetide.com/backtest"><img src="https://assets.tapetide.com/logo-filled-tight.svg" alt="Tapetide" height="64"></a>
  <h1>Tapetide Backtesting SDK for Python</h1>
  <p>
    <a href="https://tapetide.com/backtest">Try it in your browser</a> ·
    <a href="https://tapetide.com/settings/tokens">Get a token</a>
  </p>
</div>

Backtest Indian options, futures and stocks in a few lines. No data to download: lot sizes, expiries and fees are already included.

```bash
pip install "tapetide-backtesting-sdk[pandas]"   # pandas is optional
export TAPETIDE_TOKEN=...                      # from https://tapetide.com/settings/tokens
```

It works on the free Tapetide plan too. Python 3.10 or later.

## Your first backtest

```python
from tapetide_backtesting_sdk import BacktestClient, intraday, sell

client = BacktestClient()
straddle = intraday(
    "NIFTY",
    [sell.call("ATM"), sell.put("ATM")],
    entry="09:20",
    exit="15:15",
    stop_loss_pct=25,
)
result = client.run(straddle, "2025-11-01", "2026-10-31")

print(result.net_pnl, result.fees, result.trade_count)  # -8605.68 32004.78 492
print(result.caveats)  # what the numbers do not cover
```

## Write your own rules

Rules are ordinary Python. Join them with `&`, `|` and `~`, and put each one in brackets.

```python
from tapetide_backtesting_sdk import buy, ema, level, price, rsi, supertrend

breakout = intraday(
    "NIFTY",
    [buy.call("ITM1")],
    entry="09:30",
    exit="15:00",
    timeframe="5m",
    enter_when=ema(9).crosses_above(ema(21)) & (rsi(14) < 70) & (price.close > level.opening_range_high(minutes=15)),
    exit_when=supertrend(10, 3).direction < 0,
    stop_loss_pct=30,
)
```

A rule is decided on a finished candle, so it cannot look into the future.

| You can use | Examples |
|---|---|
| Prices | `price.close`, `price.high.ago(1)`, `price.close.on("15m")` |
| Indicators | `sma`, `ema`, `rsi`, `atr`, `vwap()`, `supertrend().direction`, `macd().histogram`, `bollinger().upper`, `adx().adx`, `donchian().lower`, `volume_sma` |
| Levels | `level.prev_day_high`, `level.gap_pct`, `level.day_high`, `level.pivot`, `level.vix_prev_close`, `level.pcr_oi`, `level.max_pain`, `level.n_session_high(252)` |
| Candles | `pattern.green()`, `pattern.hammer(max_body_pct=30, min_lower_wick_pct=60, max_upper_wick_pct=10)`, `captured("high", at="14:20")` |
| Arithmetic | `price.close > ema(20) + 1.5 * atr(14)`, `pct_diff(price.close, level.day_high) < -1` |
| Option premium | `price.close.of("combined_premium").crosses_below(vwap().of("combined_premium"))` |

## Pick strikes

`"ATM"`, `"OTM2"`, `"ITM1"`, `"1.5%"`, an exact strike such as `25000`, or:

```python
from tapetide_backtesting_sdk import strike

sell.call(strike.premium(50))  # trading near Rs 50
sell.put(strike.delta(0.2))
buy.call(strike.expected_move(1.5))  # 1.5 standard deviations, from India VIX
sell.call(strike.highest_oi())
```

## Four kinds of strategy

| Function | Use it for |
|---|---|
| `intraday(...)` | Options and futures entered and left in a day, or held overnight with `carry` |
| `positional(...)` | Options and futures held for days: `repeat="weekly"`, `exit_dte=1`, `mtm={"stop_rupees": 5000}` |
| `stock(...)` | One NSE stock or ETF |
| `basket(...)` | Several stocks with weights, or an index's members, rebalanced |

## Take the result apart

You get every trade, so you can ask new questions without running the test again.

```python
trades = result.trades

trades.stats  # win rate, profit factor, worst fall and more
trades.filter(lambda t: t.weekday != "Tue").stats  # without Tuesdays
{day: t.stats.net_pnl for day, t in trades.group_by("days_to_expiry").items()}
trades.adjust(lambda t: -0.5 * t.quantity).stats  # half a rupee more slippage a unit
trades.to_pandas()  # one row a trade
result.to_pandas()  # one row a day
result.save("straddle.json")  # Tapetide deletes its copy after 24 hours
```

Filtering shows what the same trades add up to. It is not a new backtest: a real run without Tuesdays could differ if your rules depend on earlier trades.

## Compare versions, and test longer periods

```python
sweep = client.sweep(straddle, "2025-11-01", "2026-10-31", {"stop_loss_pct": [20, 30, 40]})
print(sweep.to_pandas())
print(sweep.warning)  # set when the best version may just be luck

client.check(straddle, "2021-01-01", "2026-10-31").problems  # says why a period is too long
client.run(straddle, "2021-01-01", "2026-10-31", split=True)  # several runs, joined into one result
```

Each version and each part is a backtest of its own. `check()` does not run one. A sweep of more than 10 runs is refused unless you pass `max_runs`.

## When something goes wrong

Every error is a `BacktestError` with a `kind`:

| Error | What to do |
|---|---|
| `AuthenticationError` | Set `TAPETIDE_TOKEN` to a working token |
| `PlanRequired` | Your account cannot run this one. The message says why |
| `DailyLimitReached` | Wait until `error.resets_at` |
| `InvalidStrategy` | Fix what `error.problems` says. Nothing was charged |
| `ServerBusy`, `ConnectionFailed` | Already retried for you. Try again in a minute |
| `RunFailed`, `RunNotFound` | Read the message, then run it again |

A dropped connection never starts a second run. If waiting is cut off, the error's `run_id` lets you pick the run up again with `client.get_run(run_id).wait()`. If a sweep or a split run stops halfway, `error.finished` has the results that were already done.

## More control

- `strategy.to_request(start, end)` shows the exact JSON that is sent.
- `spec={...}` and `request={...}` add any setting that has no argument here.
- `Strategy.from_request({...})` runs a request an AI app wrote.
- `client.submit(...)` starts a run without waiting; `client.get_run(id).wait()` picks it up later.
- `client.request_feature("...")` tells us what is missing.

Your own Python code cannot run inside the backtest. Rules are written with the building blocks above.

## Usage reports

The SDK sends anonymous usage reports, so we can see which features people use and what they miss.

- **Sent:** names of features and indicators, candle sizes, index names such as NIFTY, how long the period was, whether the run worked, the reason if it was refused (with your values removed), the SDK and Python versions, the operating system, and a random id for the computer.
- **Never sent:** your token, account, strategy values, stock names, dates, results, file names or code. Text you give `request_feature()` is sent as written.
- **Turn it off:** `TAPETIDE_TELEMETRY=off`, `DO_NOT_TRACK=1`, or `BacktestClient(telemetry=False)`.
- **See it:** `TAPETIDE_TELEMETRY=debug` shows each report instead of sending it.

## Good to know

- **Past results are simulated and do not predict future results.** This is a research tool, not investment advice. Tapetide is not a SEBI-registered investment advisor.
- The SDK never places orders.
- The code is MIT licensed. Tapetide's service and results are covered by the [Terms of Use](https://tapetide.com/terms).
