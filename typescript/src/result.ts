import { Trades, maxDrawdown } from "./analysis.js";
import { used } from "./telemetry.js";
import { ownOrders, pair } from "./trades.js";
import type { Json } from "./transport.js";

const FORMAT = 1;

/** What a finished backtest gives back. The headline figures come from Tapetide. */
export class Result {
  readonly #raw: Json;
  #trades?: Trades;

  constructor(raw: Json, readonly request: Json, readonly runIds: string[]) {
    const sessions = raw.sessions.map(({ date, equity_paise }: Json) => ({ date, equity_paise }));
    this.#raw = { ...raw, trades: ownOrders(raw.trades), sessions };
  }

  /** Profit or loss in rupees, after fees and slippage. */
  get netPnl(): number { return this.#raw.trade_stats.reconciliation.net_pnl_paise / 100; }
  get fees(): number { return this.#raw.costs.fees_paise / 100; }
  get slippage(): number { return this.#raw.costs.slippage_paise / 100; }
  get tradeCount(): number { return this.#raw.trade_stats.round_trips.count; }
  get winRatePct(): number | null { return this.trades.stats.winRatePct; }
  /** The deepest fall of the account from its highest day-end value, in rupees. */
  get maxDrawdown(): number { return maxDrawdown(this.daily.map((day) => day.pnl)); }

  /** Every completed trade. A position still open on the last day is not in here. */
  get trades(): Trades {
    if (!this.#trades) used("trades");
    return (this.#trades ??= new Trades(pair(this.#raw.trades)));
  }

  /** One row a trading day; `equity` is the account's value at the close. */
  get daily(): { date: string; pnl: number; equity: number }[] {
    let before: number = this.#raw.opening_capital.paise;
    return this.#raw.sessions.map((day: Json) => {
      const row = { date: day.date, pnl: (day.equity_paise - before) / 100, equity: day.equity_paise / 100 };
      before = day.equity_paise;
      return row;
    });
  }

  /** What these numbers do not cover. Show them next to the result. */
  get caveats(): string[] {
    const { warnings, coverage, trade_stats, disclosure } = this.#raw;
    const open = trade_stats.open_at_window_end?.round_trips
      ? ["A position was still open on the last day, so part of the profit or loss is not final."]
      : [];
    return [
      ...(warnings ?? []), ...(coverage?.derived_lot_symbols ?? []), ...open, disclosure,
      "Past results are simulated and do not predict future results.",
    ];
  }

  /** Everything Tapetide reported except the trade and day lists. */
  get summary(): Json {
    const { trades: _trades, sessions: _sessions, ...rest } = this.#raw;
    return rest;
  }

  /** For `JSON.stringify(result)`. Tapetide deletes its own copy after 24 hours, so keep this one. */
  toJSON(): Json {
    return { format: FORMAT, run_ids: this.runIds, request: this.request, result: this.#raw };
  }

  /** Read back what `JSON.stringify(result)`, or the Python SDK's `result.save()`, wrote. */
  static fromJSON(saved: Json): Result {
    if (saved.format !== FORMAT) throw new TypeError("This was not saved by this version of the Tapetide Backtesting SDK.");
    return new Result(saved.result, saved.request, saved.run_ids);
  }
}
