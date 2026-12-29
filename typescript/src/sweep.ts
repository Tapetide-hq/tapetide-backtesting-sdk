import type { Result } from "./result.js";

const FEW_TRADES = 30;
const SMALL_LEAD = 0.1;

export interface SweepRun { settings: Record<string, unknown>; result: Result }

export function combinations(grid: Record<string, unknown[]>): Record<string, unknown>[] {
  const settings = Object.entries(grid);
  if (!settings.length || settings.some(([, values]) => !values?.length)) {
    throw new TypeError("Give at least one setting with values, such as { stopLossPct: [20, 30] }.");
  }
  return settings.reduce<Record<string, unknown>[]>(
    (sofar, [name, values]) => sofar.flatMap((one) => values.map((value) => ({ ...one, [name]: value }))), [{}],
  );
}

/** Several versions of one strategy, side by side, in grid order. */
export class Sweep {
  constructor(readonly runs: SweepRun[]) {}

  /** Highest net P&L first. */
  ranked(): SweepRun[] { return [...this.runs].sort((a, b) => b.result.netPnl - a.result.netPnl); }

  /** Why the best version may just be luck. Always show it with the best version. */
  get warning(): string | null {
    const [first, second] = this.ranked().map((run) => run.result);
    if (!first || !second) return null;
    const size = Math.max(Math.abs(first.netPnl), Math.abs(second.netPnl));
    const reasons = [];
    if (first.tradeCount < FEW_TRADES) reasons.push(`it made only ${first.tradeCount} trades`);
    if (size === 0 || (first.netPnl - second.netPnl) / size < SMALL_LEAD) reasons.push("it beat the next one by less than 10%");
    if (!reasons.length) return null;
    return `Picked from ${this.runs.length} versions, the best may be luck: ${reasons.join(" and ")}. Test it on another period.`;
  }
}
