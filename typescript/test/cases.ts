/** The same strategies as python/tests/cases.py. Both must produce fixtures/requests.json. */
import {
  adx, atr, basket, bollinger, buy, captured, donchian, ema, indicator, intraday, level, macd, pattern, pctDiff, positional, price,
  rsi, sell, signalBar, sma, stock, strike, supertrend, volume, volumeSma, vwap, type Strategy,
} from "../src/index.js";

export const STRADDLE = [sell.call("ATM"), sell.put("ATM")];
export const RECENT: [string, string] = ["2026-10-05", "2026-10-16"];
const YEAR: [string, string] = ["2025-11-03", "2026-10-30"];
const NIFTY = { underlying: "NIFTY", exit: "15:00" };

export const CASES: Record<string, [Strategy, [string, string]]> = {
  straddle: [intraday({ underlying: "NIFTY", legs: STRADDLE, entry: "09:20", exit: "15:15", stopLossPct: 25 }), YEAR],
  exits: [intraday({
    ...NIFTY, legs: STRADDLE, entry: "09:20", entryUntil: "09:30", stopLossPoints: 30, targetRr: 2, trailStop: true, stopToCost: true,
    reentryAfterStop: 2, reentryStrike: "reselect", reentryUntil: "13:00", maxLossRupees: 5000, takeProfitRupees: 8000,
    weekdays: ["mon", "tue"], slippage: { pct: 0.5 }, capital: 500000,
    profitLock: { activateAtRupees: 2000, lockRupees: 1000, trailStepRupees: 500, trailLockRupees: 250 },
  }), RECENT],
  combined_premium: [intraday({
    underlying: "NIFTY", legs: STRADDLE, entry: "09:20", exit: "15:15", fill: "close", combinedPremium: { stopPct: 20, targetPct: 40 },
  }), RECENT],
  reentry_at_cost: [intraday({ underlying: "NIFTY", legs: STRADDLE, entry: "09:20", exit: "15:15", stopLossPct: 25, reentryAtCost: 2 }), RECENT],
  crossover: [intraday({
    ...NIFTY, legs: [buy.call("ITM1")], entry: "09:30", entryUntil: "14:00", timeframe: "5m", maxEntriesPerSession: 2,
    enterWhen: ema(9).crossesAbove(ema(21)).and(rsi(14).lt(70), price.close.gt(level("opening_range_high", { minutes: 15 }))),
    exitWhen: supertrend(10, 3).direction.lt(0).or(price.close.lt(signalBar.low)),
  }), RECENT],
  arithmetic: [intraday({
    ...NIFTY, legs: [buy.put("OTM1")], entry: "09:30", timeframe: "15m",
    enterWhen: price.close.lt(ema(20).minus(atr(14).times(1.5)))
      .and(pctDiff(price.close, level("day_high")).gt(-0.1).not())
      .and(price.close.minus(price.open).abs().gt(5))
      .and(price.high.dividedBy(price.low).gt(1)),
  }), RECENT],
  indicators: [intraday({
    ...NIFTY, legs: [buy.call("ATM")], entry: "09:30", timeframe: "5m",
    enterWhen: macd().histogram.gt(0).and(bollinger().upper.gt(price.close), adx().adx.gt(20))
      .or(donchian(20).upper.ago(1).lt(price.close).and(sma(20).on("15m").lt(price.close.shiftPct(0.1)))),
  }), RECENT],
  pattern_and_capture: [intraday({
    ...NIFTY, legs: [buy.call("ATM")], entry: "09:30", timeframe: "5m",
    enterWhen: pattern("green").and(pattern("doji", { maxBodyPct: 10 }).not(), price.close.gt(captured("high", { at: "09:30" }))),
    exitWhen: price.close.lt(captured("low", { entryBar: true })),
  }), RECENT],
  alert_candle: [intraday({
    ...NIFTY, legs: [buy.put("ATM")], entry: "09:30", timeframe: "5m",
    enterWhen: price.close.on("1m").lt(captured("low", { whenLast: price.low.gt(ema(5)) }, { withinBars: 1 })),
  }), RECENT],
  premium_rules: [intraday({
    ...NIFTY, legs: STRADDLE, entry: "09:30", timeframe: "1m",
    enterWhen: price.close.of("combined_premium").crossesBelow(vwap().of("combined_premium")),
  }), RECENT],
  session_gate: [intraday({
    underlying: "NIFTY", legs: [sell.call("1.5%"), sell.put("1.5%")], entry: "09:20", exit: "15:15", stopLossPct: 50,
    onlyWhen: level("vix_prev_close").gt(11).and(level("gap_pct").lt(1), level("pcr_oi", { atmStrikes: 10 }).gt(0.5)),
    events: [{ skip: "rbi_policy" }, { skip: "holiday", daysBefore: 1 }], dteAtMost: 2, dteBasis: "trading",
  }), RECENT],
  strikes: [intraday({
    underlying: "NIFTY", entry: "09:20", exit: "15:15",
    legs: [
      sell.call(strike.premium(50)), sell.put(strike.delta(0.2)),
      buy.call(strike.expectedMove(1.5, { horizonDays: 7 })), buy.put(strike.percent(2, { round: "otm" })),
    ],
  }), RECENT],
  risk_sizing: [intraday({
    underlying: "NIFTY", legs: [buy.call("ATM")], entry: "09:20", exit: "15:15", stopLossPct: 30, capital: 1_000_000,
    sizing: { mode: "risk_pct", value: 1 }, partialExit: [{ fraction: 0.5, targetRr: 1, stopToCost: true }],
  }), RECENT],
  sides: [intraday({
    underlying: "NIFTY", entry: "10:16", exit: "15:15", timeframe: "1m", stopLossPct: 30,
    sides: [
      { name: "up", legs: [buy.call("ATM")], enterWhen: price.close.crossesAbove(level("opening_range_high", { minutes: 60 })) },
      { name: "down", legs: [buy.put("ATM")], enterWhen: price.close.crossesBelow(level("opening_range_low", { minutes: 60 })) },
    ],
  }), RECENT],
  index_future: [intraday({
    underlying: "NIFTY", legs: [buy.future()], entry: "09:30", exit: "15:15", expiry: "monthly", timeframe: "5m", stopLossPoints: 40,
    enterWhen: price.close.gt(vwap()).and(volume().gt(volumeSma(20))),
    underlyingExit: { direction: "up", target: { points: 100 } },
  }), RECENT],
  overnight: [intraday({ underlying: "NIFTY", legs: [buy.call("ATM")], entry: "15:15", carry: { exitAt: "09:20" }, expiry: "next_weekly" }), RECENT],
  stock_option: [intraday({ underlying: "RELIANCE", legs: STRADDLE, entry: "09:30", exit: "15:00", expiry: "monthly" }), RECENT],
  banknifty_monthly: [intraday({ underlying: "BANKNIFTY", legs: STRADDLE, entry: "09:20", exit: "15:15", expiry: "monthly" }), RECENT],
  weekly_condor: [positional({
    underlying: "NIFTY", legs: [sell.call("2%"), sell.put("2%"), buy.call("4%"), buy.put("4%")], repeat: "weekly", dteAtMost: 6, exitDte: 1,
    mtm: { stopRupees: 5000, targetRupees: 4000 },
  }), YEAR],
  daily_signal: [positional({
    underlying: "NIFTY", legs: [buy.call("ATM")], repeat: "monthly", enterWhen: price.close.gt(sma(50)), exitWhen: price.close.lt(sma(20)),
  }), YEAR],
  covered_call: [positional({ underlying: "NIFTY", legs: [buy.future(), sell.call("2%")], repeat: "monthly" }), YEAR],
  swing_stock: [stock({
    symbol: "TCS", leg: buy.shares({ capitalPct: 100 }), enterWhen: ema(20).crossesAbove(ema(50)), exitWhen: price.close.lt(ema(50)), stopLossPct: 8,
  }), YEAR],
  week_chart_stock: [stock({
    symbol: "INFY", leg: buy.shares(10), timeframe: "1w",
    enterWhen: supertrend(10, 3).direction.gt(0), exitWhen: supertrend(10, 3).direction.lt(0),
  }), ["2024-01-01", "2026-10-30"]],
  weights: [basket({ stocks: { TCS: 40, INFY: 30, RELIANCE: 30 }, rebalance: "quarterly", slippagePct: 0.1 }), YEAR],
  index_members: [basket({
    index: "NIFTY BANK", weighting: "equal_held", enterWhen: price.close.gt(sma(50)), exitWhen: price.close.lt(sma(50)),
    marketWhen: price.close.gt(ema(100)),
  }), YEAR],
  any_indicator_name: [intraday({
    ...NIFTY, legs: [buy.call()], entry: "09:30", timeframe: "5m", enterWhen: indicator("rsi", { period: 7 }).gt(60),
  }), RECENT],
};
