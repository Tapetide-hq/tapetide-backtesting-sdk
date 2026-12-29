/** Longer tests: cut a period into runs Tapetide accepts, and join their results. */
import { Result } from "./result.js";
import type { Json } from "./transport.js";

const DAY = 86_400_000;
const iso = (time: number) => new Date(time).toISOString().slice(0, 10);

/** Consecutive periods of at most this many weekdays. */
export function splitPeriod(start: string, end: string, weekdaysPerRun: number): [string, string][] {
  const parts: [string, string][] = [];
  let first = Date.parse(start);
  let count = 0;
  for (let day = first; day <= Date.parse(end); day += DAY) {
    if ([0, 6].includes(new Date(day).getUTCDay())) continue;
    if (count === weekdaysPerRun) {
      parts.push([iso(first), iso(day - DAY)]);
      first = day;
      count = 0;
    }
    count++;
  }
  return [...parts, [iso(first), end]];
}

/** One result from consecutive runs. Each run began again with the opening capital. */
export function join(results: Result[], request: Json): Result {
  const raws: Json[] = results.map((result) => result.toJSON().result);
  const sessions: Json[] = [];
  let earned = 0;
  for (const raw of raws) {
    for (const day of raw.sessions) sessions.push({ ...day, equity_paise: day.equity_paise + earned });
    earned += raw.trade_stats.reconciliation.net_pnl_paise;
  }
  const total = (read: (raw: Json) => number) => raws.reduce((sum, raw) => sum + read(raw), 0);
  const note = `This result joins ${raws.length} runs. Each run started again with the opening capital, so sizing did not compound across them.`;
  const joined = {
    underlying: raws[0]!.underlying,
    opening_capital: raws[0]!.opening_capital,
    disclosure: raws[0]!.disclosure,
    warnings: [note, ...raws.flatMap((raw) => raw.warnings ?? [])],
    coverage: { derived_lot_symbols: raws.flatMap((raw) => raw.coverage?.derived_lot_symbols ?? []) },
    costs: { fees_paise: total((raw) => raw.costs.fees_paise), slippage_paise: total((raw) => raw.costs.slippage_paise) },
    trade_stats: {
      round_trips: { count: total((raw) => raw.trade_stats.round_trips.count) },
      open_at_window_end: { round_trips: total((raw) => raw.trade_stats.open_at_window_end?.round_trips ?? 0) },
      reconciliation: { net_pnl_paise: earned },
    },
    sessions,
    trades: raws.flatMap((raw) => raw.trades),
  };
  return new Result(joined, request, results.flatMap((result) => result.runIds));
}
