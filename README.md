<div align="center">
  <a href="https://tapetide.com/backtest"><img src="https://assets.tapetide.com/logo-filled-tight.svg" alt="Tapetide" height="72"></a>
  <h1>Tapetide Backtesting SDK</h1>
  <p><strong>Write an Indian trading strategy in a few lines of Python or TypeScript. See how it would have done on past NSE and BSE prices.</strong><br>
    NIFTY, BANKNIFTY and SENSEX options, stock options, futures and stocks. No price data to download.</p>
  <p>
    <a href="https://tapetide.com/backtest"><img src="docs/images/button-try.svg" alt="Try it in your browser" height="44"></a>
  </p>
  <p>
    <a href="https://pypi.org/project/tapetide-backtesting-sdk/"><img src="https://img.shields.io/pypi/v/tapetide-backtesting-sdk?label=pypi&color=0a8466" alt="PyPI version"></a>
    <a href="https://www.npmjs.com/package/@tapetide/backtesting-sdk"><img src="https://img.shields.io/npm/v/@tapetide/backtesting-sdk?label=npm&color=0a8466" alt="npm version"></a>
    <a href="https://github.com/Tapetide-hq/tapetide-backtesting-sdk/actions/workflows/ci.yml"><img src="https://github.com/Tapetide-hq/tapetide-backtesting-sdk/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0a8466" alt="MIT license"></a>
  </p>
  <p>
    <a href="https://tapetide.com/backtest">Website</a> ·
    <a href="#quick-start">Quick start</a> ·
    <a href="#what-you-can-test">What you can test</a> ·
    <a href="#strategies-to-copy">Examples</a> ·
    <a href="python/README.md">Python guide</a> ·
    <a href="typescript/README.md">TypeScript guide</a> ·
    <a href="https://github.com/Tapetide-hq/indian-stock-market-strategy-backtesting-mcp">Backtesting MCP</a>
  </p>
</div>

<p align="center">
  <a href="https://tapetide.com/backtest"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.svg">
    <img src="docs/images/hero-light.svg" alt="Python code tests a NIFTY 9:20 straddle and gets the report: a loss of ₹8,606 after fees over one year, 492 trades and the profit curve" width="100%">
  </picture></a>
</p>

This is an **open-source SDK for backtesting Indian options, futures and stocks**. You write the strategy in your own code. Tapetide runs it on past prices, with the right lot sizes, expiries and fees, and gives you every trade to work with.

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/steps-dark.svg">
    <img src="docs/images/steps-light.svg" alt="Write the strategy, check it, run it on past prices, explore every trade" width="100%">
  </picture>
</p>

## Quick start

**1. Get a token** at [tapetide.com/settings/tokens](https://tapetide.com/settings/tokens). It works on the free plan too.

**2. Install it.**

```bash
pip install "tapetide-backtesting-sdk[pandas]"     # Python
npm install @tapetide/backtesting-sdk              # TypeScript or JavaScript
export TAPETIDE_TOKEN=your_token_here
```

**3. Run your first backtest.**

```python
from tapetide_backtesting_sdk import BacktestClient, intraday, sell

straddle = intraday(
    "NIFTY", [sell.call("ATM"), sell.put("ATM")],
    entry="09:20", exit="15:15", stop_loss_pct=25,
)
result = BacktestClient().run(straddle, "2025-11-01", "2026-10-31")
print(result.net_pnl, result.trade_count)   # -8605.68 492
```

<details>
<summary><strong>The same in TypeScript</strong></summary>

```ts
import { BacktestClient, intraday, sell } from "@tapetide/backtesting-sdk";

const straddle = intraday({
  underlying: "NIFTY", legs: [sell.call("ATM"), sell.put("ATM")],
  entry: "09:20", exit: "15:15", stopLossPct: 25,
});
const result = await new BacktestClient().run(straddle, "2025-11-01", "2026-10-31");
console.log(result.netPnl, result.tradeCount);   // -8605.68 492
```

</details>

## Why use it

<table>
  <tr>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/fees-dark.svg">
        <img src="docs/images/fees-light.svg" alt="₹23,399 profit before fees, ₹32,005 of fees, ₹8,606 loss after fees" width="100%">
      </picture>
      <br><strong>Fees are taken off for you</strong>
      <br>Brokerage, STT, exchange charges, SEBI fee, stamp duty and GST on NSE trades. Here they turned a profit into a loss.
    </td>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/explore-dark.svg">
        <img src="docs/images/explore-light.svg" alt="The same run by days to expiry: it made money on expiry day and the day before, and lost money four to six days before expiry" width="100%">
      </picture>
      <br><strong>Ask your own questions of the trades</strong>
      <br><code>result.trades.group_by("days_to_expiry")</code> shows when the strategy made and lost money. No second test needed.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/stops-dark.svg">
        <img src="docs/images/stops-light.svg" alt="The same straddle with six stop losses. Only the 30% stop made money" width="100%">
      </picture>
      <br><strong>Compare versions, honestly</strong>
      <br><code>client.sweep(...)</code> tests several settings and warns you when the best one may just be luck.
    </td>
    <td width="50%" valign="top">
      <br><strong>Built for real code</strong>
      <ul>
        <li><strong>A quick check</strong> names every mistake before the test runs.</li>
        <li><strong>Clear errors</strong> your code can act on.</li>
        <li><strong>A dropped connection</strong> never starts a second run.</li>
        <li><strong>pandas tables</strong> of trades and days in Python.</li>
        <li><strong>Longer periods</strong> are split into parts and joined for you.</li>
        <li><strong>Warnings</strong> come with every result, so you know what the numbers do not cover.</li>
      </ul>
    </td>
  </tr>
</table>

The charts come from real runs: one lot, November 2025 to October 2026, no slippage. [See a full report](https://tapetide.com/backtest).

## What you can test

<table>
  <tr>
    <td width="33%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/strikes-dark.webp">
        <img src="docs/images/strikes-light.webp" alt="Choosing the at-the-money strike of an option chain" width="100%">
      </picture>
      <br><strong>Pick your strikes</strong>
      <br><code>"ATM"</code>, <code>"OTM2"</code>, <code>"1.5%"</code>, <code>strike.premium(50)</code> or <code>strike.delta(0.2)</code>.
    </td>
    <td width="33%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/reentry-dark.webp">
        <img src="docs/images/reentry-light.webp" alt="A 25% stop loss is hit and the option is sold again" width="100%">
      </picture>
      <br><strong>Add stops and re-entry</strong>
      <br>Stop loss, target, trailing stop, profit lock, daily loss limit, and when to get back in.
    </td>
    <td width="33%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/signals-dark.webp">
        <img src="docs/images/signals-light.webp" alt="Buying when two moving averages cross" width="100%">
      </picture>
      <br><strong>Write your own rules</strong>
      <br>EMA, RSI, Supertrend, MACD, VWAP, opening range, candles, India VIX, open interest and arithmetic on them.
    </td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/coverage-dark.svg">
    <img src="docs/images/coverage-light.svg" alt="How far back each market can be tested, with daily and 1-minute prices" width="100%">
  </picture>
</p>

<details>
<summary><strong>Start dates as a table</strong></summary>

| Market | Daily prices from | 1-minute prices from |
|---|---|---|
| NIFTY options | 2019 | January 2021 |
| BANKNIFTY options | 2019 | August 2021 |
| FINNIFTY options | 2021 | June 2026 |
| MIDCPNIFTY options | 2022 | June 2026 |
| SENSEX and BANKEX options | 2024 | June 2026 |
| Stock options | 2019, varies by stock | mid-2026 |
| Index and stock futures | 2019 | May 2026 |
| NSE stocks (cash) | 2005, varies by stock | 2018, varies by stock |

</details>

**What it cannot do**

- Run your own code inside the test. Rules are written with the building blocks above.
- Give you market prices to download.
- Test crypto, forex, commodities or markets outside India.
- Pick stocks by a ranking, such as the top ten by momentum. Name the stocks or an index.
- Place real orders.
- Charge full taxes on SENSEX and BANKEX trades by default. They use a flat fee per lot for now.

## Strategies to copy

**EMA crossover with an opening range filter**

```python
from tapetide_backtesting_sdk import buy, ema, intraday, level, price, rsi, supertrend

breakout = intraday(
    "NIFTY", [buy.call("ITM1")],
    entry="09:30", exit="15:00", timeframe="5m",
    enter_when=ema(9).crosses_above(ema(21))
    & (rsi(14) < 70)
    & (price.close > level.opening_range_high(minutes=15)),
    exit_when=supertrend(10, 3).direction < 0,
    stop_loss_pct=30,
)
```

**Weekly iron condor**

```python
from tapetide_backtesting_sdk import buy, positional, sell

condor = positional(
    "NIFTY", [sell.call("2%"), sell.put("2%"), buy.call("4%"), buy.put("4%")],
    repeat="weekly", dte_at_most=6, exit_dte=1, mtm={"stop_rupees": 5000, "target_rupees": 4000},
)
```

**20-delta strangle on calm days**

```python
from tapetide_backtesting_sdk import intraday, level, sell, strike

strangle = intraday(
    "NIFTY", [sell.call(strike.delta(0.2)), sell.put(strike.delta(0.2))],
    entry="09:30", exit="15:10", stop_loss_pct=30, trail_stop=True,
    only_when=level.vix_prev_close < 16,
)
```

**Swing trade in a stock**

```python
from tapetide_backtesting_sdk import buy, ema, stock

swing = stock(
    "RELIANCE", buy.shares(capital_pct=100),
    enter_when=ema(20).crosses_above(ema(50)), exit_when=ema(20).crosses_below(ema(50)),
)
```

**Then dig into the trades**

```python
trades = result.trades
trades.stats                                          # win rate, profit factor, worst fall and more
trades.filter(lambda t: t.weekday != "Wed").stats     # without Wednesdays
trades.adjust(lambda t: -0.5 * t.quantity).stats      # with half a rupee more slippage a unit
trades.to_pandas()                                    # your own analysis from here
```

Everything else is in the [Python guide](python/README.md) and the [TypeScript guide](typescript/README.md).

## Privacy and security

- **It cannot trade.** It never places orders, connects to a broker or moves money.
- **Usage reports are anonymous.** They name the features used, never your values, results or token. Turn them off with `TAPETIDE_TELEMETRY=off`. [What is sent](python/README.md#usage-reports).
- **No required dependencies.** pandas is optional.
- **Your token and data.** See [SECURITY.md](SECURITY.md) and the [privacy policy](https://tapetide.com/privacy).

## SDK, MCP or website?

| | This SDK | [Backtesting MCP](https://github.com/Tapetide-hq/indian-stock-market-strategy-backtesting-mcp) | [Website](https://tapetide.com/backtest) |
|---|---|---|---|
| Best for | Your own scripts, notebooks and apps | Asking Claude, ChatGPT or Cursor | Trying an idea quickly |
| You write | Python or TypeScript | Plain English | Plain English |

One Tapetide account works for all three, on the free plan too.

**Using an AI coding tool?** Give it [llms.txt](llms.txt), or the ready-made skill in [skills/tapetide-backtest](skills/tapetide-backtest/SKILL.md).

## FAQ

**Is it free?** The code is open source under the MIT license, and it works on the free Tapetide plan too.

**How long does a backtest take?** Most finish within a few minutes. One 1-minute options test covers up to about 20 months. For a longer period use `split=True`: it runs several parts and joins them.

**Can I sell something I build with it?** The code, yes. Tapetide's service and results follow the [Terms of Use](https://tapetide.com/terms). For business use, [contact us](https://tapetide.com/contact).

**Does a good backtest mean I will make money?** No. Past results are simulated and do not predict future results. This is a research tool, not investment advice, and Tapetide is not a SEBI-registered investment advisor.

## Learn more

- [Backtest a strategy in your browser](https://tapetide.com/backtest)
- [Backtest Indian stocks with AI and Python](https://tapetide.com/mcp/guides/backtest-indian-stocks-ai)
- [Backtest an options strategy with Claude](https://tapetide.com/mcp/guides/backtest-options-strategy-claude)
- [What is India VIX?](https://tapetide.com/learn/what-is-india-vix)

<details>
<summary><strong>Working on the SDK</strong></summary>

`fixtures/requests.json` holds the request both packages must produce for the same 26 strategies. Change it on purpose, never to make a test pass.

```bash
cd python && uv run pytest && uv run mypy src && uv run ruff check .
cd typescript && bun install && bun run typecheck && bun test
cd python && TAPETIDE_TOKEN=... uv run pytest -m live      # uses one backtest
```

</details>
