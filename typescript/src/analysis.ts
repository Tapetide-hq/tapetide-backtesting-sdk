/** Numbers worked out on the user's computer from the strategy's own trades. */
import type { Trade } from "./trades.js";

/** `null` means the figure cannot be worked out, never zero. */
export interface Stats {
  netPnl: number;
  fees: number;
  trades: number;
  winRatePct: number | null;
  averageWin: number | null;
  averageLoss: number | null;
  profitFactor: number | null;
  /** Rupees, on the running total at each day's end. */
  maxDrawdown: number;
  bestDay: number | null;
  worstDay: number | null;
}

type GroupName = "weekday" | "month" | "year" | "exitReason" | "daysToExpiry" | "kind" | "side" | "symbol";

/** A set of trades you can filter, group and re-cost without running the test again. */
export class Trades implements Iterable<Trade> {
  readonly #trades: readonly Trade[];
  constructor(trades: Iterable<Trade>) { this.#trades = [...trades]; }

  get length(): number { return this.#trades.length; }
  [Symbol.iterator](): Iterator<Trade> { return this.#trades[Symbol.iterator](); }
  toArray(): Trade[] { return this.#trades.map((trade) => ({ ...trade })); }

  /** Only some trades: `trades.filter((t) => t.weekday !== "Fri")`. */
  filter(keep: (trade: Trade) => boolean): Trades { return new Trades(this.#trades.filter(keep)); }

  /** Add rupees to each trade's P&L: `trades.adjust((t) => -0.5 * t.quantity)` for extra slippage. */
  adjust(change: (trade: Trade) => number): Trades {
    return new Trades(this.#trades.map((trade) => ({ ...trade, pnl: round(trade.pnl + change(trade)) })));
  }

  /** Split by a named field, or by a function. */
  groupBy(key: GroupName | ((trade: Trade) => unknown)): Map<unknown, Trades> {
    const choose = typeof key === "function" ? key : (trade: Trade) => (key === "year" ? trade.exitDate.slice(0, 4) : trade[key]);
    const groups = new Map<unknown, Trade[]>();
    for (const trade of this.#trades) {
      const name = choose(trade);
      groups.set(name, [...(groups.get(name) ?? []), trade]);
    }
    return new Map([...groups].map(([name, trades]) => [name, new Trades(trades)]));
  }

  /** Net P&L by exit date. */
  dailyPnl(): { date: string; pnl: number }[] {
    const days = new Map<string, number>();
    for (const trade of this.#trades) days.set(trade.exitDate, (days.get(trade.exitDate) ?? 0) + trade.pnl);
    return [...days].sort(([a], [b]) => (a < b ? -1 : 1)).map(([date, pnl]) => ({ date, pnl: round(pnl) }));
  }

  get stats(): Stats {
    const pnls = this.#trades.map((trade) => trade.pnl);
    const wins = pnls.filter((pnl) => pnl > 0);
    const losses = pnls.filter((pnl) => pnl < 0);
    const days = this.dailyPnl().map((day) => day.pnl);
    return {
      netPnl: round(sum(pnls)),
      fees: round(sum(this.#trades.map((trade) => trade.fees))),
      trades: pnls.length,
      winRatePct: pnls.length ? round((100 * wins.length) / pnls.length) : null,
      averageWin: mean(wins),
      averageLoss: mean(losses),
      profitFactor: losses.length ? Math.round((sum(wins) / -sum(losses)) * 1e4) / 1e4 : null,
      maxDrawdown: maxDrawdown(days),
      bestDay: days.length ? days.reduce((a, b) => Math.max(a, b)) : null,
      worstDay: days.length ? days.reduce((a, b) => Math.min(a, b)) : null,
    };
  }
}

/** The deepest fall of the running total from its highest point so far, in rupees. */
export function maxDrawdown(dailyPnl: number[]): number {
  let total = 0, peak = 0, deepest = 0;
  for (const pnl of dailyPnl) {
    total += pnl;
    peak = Math.max(peak, total);
    deepest = Math.max(deepest, peak - total);
  }
  return round(deepest);
}

// Whole paise are added, so long lists of trades do not pick up rounding errors.
const sum = (values: number[]) => values.reduce((total, value) => total + Math.round(value * 100), 0) / 100;
const mean = (values: number[]) => (values.length ? round(sum(values) / values.length) : null);
const round = (value: number) => Math.round(value * 100) / 100;
