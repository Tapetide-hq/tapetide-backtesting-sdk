<div align="center">
  <a href="https://tapetide.com/backtest"><img src="https://assets.tapetide.com/logo-filled-tight.svg" alt="Tapetide" height="64"></a>
  <h1>Tapetide Backtesting SDK for TypeScript and JavaScript</h1>
  <p>
    <a href="https://tapetide.com/backtest">Try it in your browser</a> ·
    <a href="https://tapetide.com/settings/tokens">Get a token</a>
  </p>
</div>

Backtest Indian options, futures and stocks in a few lines. No data to download: lot sizes, expiries and fees are already included.

```bash
npm install @tapetide/backtesting-sdk
export TAPETIDE_TOKEN=...             # from https://tapetide.com/settings/tokens
```

It works on the free Tapetide plan too. Node.js 18 or later, or Bun. Use it on a server or in a script, not in a web page: visitors could read your token.

## Your first backtest

```ts
import { BacktestClient, intraday, sell } from "@tapetide/backtesting-sdk";

const client = new BacktestClient();
const straddle = intraday({
  underlying: "NIFTY", legs: [sell.call("ATM"), sell.put("ATM")],
  entry: "09:20", exit: "15:15", stopLossPct: 25,
});
const result = await client.run(straddle, "2025-11-01", "2026-10-31");

console.log(result.netPnl, result.fees, result.tradeCount);   // -8605.68 32004.78 492
console.log(result.caveats);                                  // what the numbers do not cover
```

## Write your own rules

Join rules with `.and()`, `.or()` and `.not()`.

```ts
import { buy, ema, level, price, rsi, supertrend } from "@tapetide/backtesting-sdk";

const breakout = intraday({
  underlying: "NIFTY", legs: [buy.call("ITM1")],
  entry: "09:30", exit: "15:00", timeframe: "5m",
  enterWhen: ema(9).crossesAbove(ema(21)).and(rsi(14).lt(70), price.close.gt(level("opening_range_high", { minutes: 15 }))),
  exitWhen: supertrend(10, 3).direction.lt(0),
  stopLossPct: 30,
});
```

A rule is decided on a finished candle, so it cannot look into the future.

| You can use | Examples |
|---|---|
| Prices | `price.close`, `price.high.ago(1)`, `price.close.on("15m")` |
| Indicators | `sma`, `ema`, `rsi`, `atr`, `vwap()`, `supertrend().direction`, `macd().histogram`, `bollinger().upper`, `adx().adx`, `donchian().lower`, `volumeSma` |
| Levels | `level("prev_day_high")`, `level("gap_pct")`, `level("vix_prev_close")`, `level("pcr_oi")`, `level("n_session_high", { lookbackSessions: 252 })` |
| Candles | `pattern("green")`, `pattern("doji", { maxBodyPct: 10 })`, `captured("high", { at: "14:20" })` |
| Arithmetic | `price.close.gt(ema(20).plus(atr(14).times(1.5)))`, `pctDiff(price.close, level("day_high")).lt(-1)` |
| Option premium | `price.close.of("combined_premium").crossesBelow(vwap().of("combined_premium"))` |

## Pick strikes

`"ATM"`, `"OTM2"`, `"ITM1"`, `"1.5%"`, an exact strike such as `25000`, or:

```ts
import { strike } from "@tapetide/backtesting-sdk";

sell.call(strike.premium(50));             // trading near Rs 50
sell.put(strike.delta(0.2));
buy.call(strike.expectedMove(1.5));        // 1.5 standard deviations, from India VIX
sell.call(strike.highestOi());
```

## Four kinds of strategy

| Function | Use it for |
|---|---|
| `intraday(...)` | Options and futures entered and left in a day, or held overnight with `carry` |
| `positional(...)` | Options and futures held for days: `repeat: "weekly"`, `exitDte: 1`, `mtm: { stopRupees: 5000 }` |
| `stock(...)` | One NSE stock or ETF |
| `basket(...)` | Several stocks with weights, or an index's members, rebalanced |

## Take the result apart

You get every trade, so you can ask new questions without running the test again.

```ts
const { trades } = result;

trades.stats;                                                  // win rate, profit factor, worst fall and more
trades.filter((t) => t.weekday !== "Tue").stats;               // without Tuesdays
trades.groupBy("daysToExpiry");                                // a Map of smaller sets
trades.adjust((t) => -0.5 * t.quantity).stats;                 // half a rupee more slippage a unit
result.daily;                                                  // one row a day
await writeFile("straddle.json", JSON.stringify(result));      // Tapetide deletes its copy after 24 hours
```

Filtering shows what the same trades add up to. It is not a new backtest: a real run without Tuesdays could differ if your rules depend on earlier trades.

## Compare versions, and test longer periods

```ts
const sweep = await client.sweep(straddle, "2025-11-01", "2026-10-31", { stopLossPct: [20, 30, 40] });
console.log(sweep.ranked()[0], sweep.warning);                 // the warning is set when the best may just be luck

(await client.check(straddle, "2021-01-01", "2026-10-31")).problems;            // says why a period is too long
await client.run(straddle, "2021-01-01", "2026-10-31", { split: true });       // several runs, joined into one result
```

Each version and each part is a backtest of its own. `check()` does not run one. A sweep of more than 10 runs is refused unless you pass `maxRuns`.

## When something goes wrong

Every error is a `BacktestError` with a `kind`:

| Error | What to do |
|---|---|
| `AuthenticationError` | Set `TAPETIDE_TOKEN` to a working token |
| `PlanRequired` | Your account cannot run this one. The message says why |
| `DailyLimitReached` | Wait until `error.resetsAt` |
| `InvalidStrategy` | Fix what `error.problems` says. Nothing was charged |
| `ServerBusy`, `ConnectionFailed` | Already retried for you. Try again in a minute |
| `RunFailed`, `RunNotFound` | Read the message, then run it again |

A dropped connection never starts a second run. If waiting is cut off, the error's `runId` lets you pick the run up again with `client.getRun(runId).wait()`. If a sweep or a split run stops halfway, `error.finished` has the results that were already done.

## More control

- `strategy.toRequest(start, end)` shows the exact JSON that is sent.
- `spec` and `request` add any setting that has no name here.
- `Strategy.fromRequest({...})` runs a request an AI app wrote.
- `client.submit(...)` starts a run without waiting; `client.getRun(id).wait()` picks it up later.
- `client.requestFeature("...")` tells us what is missing.

Your own code cannot run inside the backtest. Rules are written with the building blocks above.

## Usage reports

The SDK sends anonymous usage reports, so we can see which features people use and what they miss.

- **Sent:** names of features and indicators, candle sizes, index names such as NIFTY, how long the period was, whether the run worked, the reason if it was refused (with your values removed), the SDK and Node versions, the operating system, and a random id for the computer.
- **Never sent:** your token, account, strategy values, stock names, dates, results, file names or code. Text you give `requestFeature()` is sent as written.
- **Turn it off:** `TAPETIDE_TELEMETRY=off`, `DO_NOT_TRACK=1`, or `new BacktestClient({ telemetry: false })`.
- **See it:** `TAPETIDE_TELEMETRY=debug` shows each report instead of sending it.

## Good to know

- **Past results are simulated and do not predict future results.** This is a research tool, not investment advice. Tapetide is not a SEBI-registered investment advisor.
- The SDK never places orders.
- The code is MIT licensed. Tapetide's service and results are covered by the [Terms of Use](https://tapetide.com/terms).
