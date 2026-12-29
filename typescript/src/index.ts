/** Backtest Indian options, futures and stocks in a few lines. Lot sizes, expiries and fees are included. */
export { Trades, type Stats } from "./analysis.js";
export { Run, BacktestClient, type Check, type BacktestClientOptions, type WaitOptions } from "./client.js";
export {
  AuthenticationError, ConnectionFailed, DailyLimitReached, InvalidStrategy, PlanRequired, RunFailed, RunNotFound, ServerBusy,
  BacktestError, type ErrorKind,
} from "./errors.js";
export { Condition, Operand, pctDiff } from "./expressions.js";
export {
  adx, atr, bollinger, captured, donchian, ema, indicator, level, macd, pattern, price, rsi, signalBar, sma, supertrend,
  volume, volumeSma, vwap,
} from "./indicators.js";
export { buy, sell, strike, type Leg, type Strike } from "./legs.js";
export { Result } from "./result.js";
export {
  Strategy, basket, intraday, positional, stock, type BarRules, type BasketSettings, type IntradaySettings, type PositionalSettings,
  type Side, type StockSettings,
} from "./strategy.js";
export { Sweep, type SweepRun } from "./sweep.js";
export type { Trade } from "./trades.js";
export { VERSION } from "./version.js";
