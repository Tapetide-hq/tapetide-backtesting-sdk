/** The words a rule can use: prices, indicators, levels and candle patterns. */
import { Condition, Operand, need } from "./expressions.js";
import type { Json } from "./transport.js";
import { snake } from "./words.js";

/** Any indicator by name. Tapetide says so if it does not have it. */
export function indicator(name: string, params: Record<string, number> = {}, output?: string): Operand {
  const node: Json = { indicator: name };
  if (Object.keys(params).length) node.params = params;
  if (output) node.output = output;
  return new Operand({ node, needsTimeframe: true });
}

export const sma = (period: number) => indicator("sma", { period });
export const ema = (period: number) => indicator("ema", { period });
export const rsi = (period = 14) => indicator("rsi", { period });
export const atr = (period = 14) => indicator("atr", { period });
/** Session VWAP. Needs traded volume, so it works on futures, stocks and option premiums, not on an index. */
export const vwap = () => indicator("vwap");
export const volume = () => indicator("volume");
export const volumeSma = (period: number) => indicator("volume_sma", { period });

/** `value` is the line; `direction` is above 0 in an uptrend and below 0 in a downtrend. */
export const supertrend = (period = 10, multiplier = 3) => lines("supertrend", { period, multiplier }, ["value", "direction"]);
export const macd = (fast = 12, slow = 26, signal = 9) => lines("macd", { fast, slow, signal }, ["macd", "signal", "histogram"]);
export const bollinger = (period = 20, stddev = 2) => lines("bollinger", { period, stddev }, ["upper", "middle", "lower"]);
export const donchian = (period = 20) => lines("donchian", { period }, ["upper", "middle", "lower"]);
export const adx = (period = 14) => lines("adx", { period }, ["adx", "plusDi", "minusDi"]);

function lines<Name extends string>(name: string, params: Record<string, number>, outputs: Name[]): Record<Name, Operand> {
  return Object.fromEntries(outputs.map((output) => [output, indicator(name, params, snake(output))])) as Record<Name, Operand>;
}

const candle = (field: string) => new Operand({ node: { price: field }, needsTimeframe: true });

/** The candle of the underlying. */
export const price = { open: candle("open"), high: candle("high"), low: candle("low"), close: candle("close") };

/**
 * A named level: `level("prev_day_high")`, `level("opening_range_high", { minutes: 15 })`,
 * `level("vix_rank", { lookbackSessions: 100 })` or `level("pcr_oi", { atmStrikes: 5 })`.
 */
export const level = (name: string, settings: { minutes?: number; lookbackSessions?: number; atmStrikes?: number } = {}) =>
  new Operand({ node: { level: name, ...Object.fromEntries(Object.entries(settings).map(([key, value]) => [snake(key), value])) } });

/** A candle pattern: `pattern("green")`, `pattern("doji", { maxBodyPct: 10 })`. */
export function pattern(name: string, params: Record<string, number> = {}, timeframe?: string): Condition {
  const settings = Object.fromEntries(Object.entries(params).map(([key, value]) => [snake(key), value]));
  return new Condition((fallback) => ({
    pattern: name,
    timeframe: timeframe ?? need(fallback),
    ...(Object.keys(settings).length ? { params: settings } : {}),
  }));
}

/** In exit rules: the candle that triggered the entry, and the underlying's price at entry. */
export const signalBar = {
  high: new Operand({ node: { position: "signal_bar_high" } }),
  low: new Operand({ node: { position: "signal_bar_low" } }),
  entryPrice: new Operand({ node: { position: "entry_underlying" } }),
};

type Selector =
  | { at: string } | { whenFirst: Condition } | { whenLast: Condition } | { entryBar: true };

/** A price from an earlier candle, held for later: `captured("high", { at: "14:20" })`. */
export function captured(
  field: "open" | "high" | "low" | "close",
  which: Selector,
  settings: { withinBars?: number; hold?: "session" | "position" } = {},
): Operand {
  const node: Json = { captured: field };
  let condition: Condition | undefined;
  if ("at" in which) node.at = which.at;
  else if ("entryBar" in which) node.entry_bar = true;
  else if ("whenFirst" in which) (node.when_first = null), (condition = which.whenFirst);
  else (node.when_last = null), (condition = which.whenLast);
  if (settings.withinBars !== undefined) node.within_bars = settings.withinBars;
  if (settings.hold) node.hold = settings.hold;
  return new Operand({ node, needsTimeframe: true, condition });
}
