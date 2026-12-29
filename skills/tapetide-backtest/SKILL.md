---
name: tapetide-backtest
description: Use when writing Python or TypeScript that backtests Indian options, futures or stocks (NIFTY, BANKNIFTY, SENSEX, NSE stocks) with the Tapetide Backtesting SDK, or when turning a described trading strategy into code that can be tested on past prices.
---

# Backtesting with the Tapetide Backtesting SDK

Packages: `tapetide-backtesting-sdk` (Python 3.10+), `@tapetide/backtesting-sdk` (Node 18+). Token: the `TAPETIDE_TOKEN` environment variable. Never write a token into code. There is no price data to download and no way to run custom code inside the backtest.

## Steps

1. Describe the strategy with `intraday`, `positional`, `stock` or `basket`.
2. Call `client.check(strategy, start, end)`. It does not run a backtest. Fix everything in `.problems`.
3. Call `client.run(...)`. Each version in `sweep()` and each part with `split=True` is a backtest of its own. Tell the user the number before starting more than a few.
4. Report net P&L after fees, the trade count, the worst fall, and `result.caveats`. If `sweep.warning` is set, say it.

## Python

```python
from tapetide_backtesting_sdk import BacktestClient, intraday, buy, sell, ema, rsi, price, level

client = BacktestClient()
strategy = intraday(
    "NIFTY", [sell.call("ATM"), sell.put("ATM")],
    entry="09:20", exit="15:15", expiry="weekly", stop_loss_pct=25,
)
check = client.check(strategy, "2025-11-01", "2026-10-31")
if not check:
    raise SystemExit(check.problems)
result = client.run(strategy, "2025-11-01", "2026-10-31")
print(result.net_pnl, result.trade_count, result.max_drawdown, result.caveats)
```

## Common mistakes

| Wrong | Right |
|---|---|
| `rsi(14) < 30 and price.close > ema(20)` | `(rsi(14) < 30) & (price.close > ema(20))` |
| `ema(9) > ema(21)` for a crossover | `ema(9).crosses_above(ema(21))` |
| A rule with no candle size | `timeframe="5m"` on the strategy, or `.on("5m")` on the rule |
| `level.opening_range_high` | `level.opening_range_high(minutes=15)` |
| `vwap()` or `volume()` on an index | Only futures, stocks and option premiums have volume |
| `stop_loss_pct=0.25` for 25% | `stop_loss_pct=25` |
| Re-running to drop some days | `result.trades.filter(lambda t: ...)`, which needs no new run |
| Several legs with one shared stop | `combined_premium={"stop_pct": 20}` or `max_loss_rupees=5000` |
| Calling a profit certain | It is a simulation of the past |

- "Enter at 9:20" is `entry="09:20"` with the default `fill="open"`. Use `fill="close"` for that minute's close.
- Strikes: `"ATM"`, `"OTM2"`, `"ITM1"`, `"1.5%"`, `25000`, `strike.premium(50)`, `strike.delta(0.2)`.
- "Weekly condor, hold to expiry" is `positional(..., repeat="weekly")`, not `intraday`.
- 1-minute tests have a longest period; `check()` names it. `split=True` runs several and joins them.
- If a rule cannot be written, do not drop it silently: say so, and offer `client.request_feature("...")`.

TypeScript has the same functions with camelCase settings in one object, and `.and()`, `.or()`, `.not()`, `.gt()`, `.lt()` in place of operators: `ema(9).crossesAbove(ema(21)).and(rsi(14).lt(70))`.
