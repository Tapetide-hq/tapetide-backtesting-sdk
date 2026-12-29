/** Round trips, paired from Tapetide's list of the strategy's own orders. */
import type { Json } from "./transport.js";

/**
 * What the SDK keeps of an order: the strategy's own trading. Any other field is dropped.
 */
const ORDER_FIELDS = [
  "seq", "date", "at", "kind", "contract", "lots", "qty", "price", "cash", "slippage", "reason", "note",
  "max_favourable_paise", "max_adverse_paise",
];

/** One contract, from flat to a position and back to flat. `pnl` is after fees. */
export interface Trade {
  contract: string;
  symbol: string;
  kind: "call" | "put" | "future" | "equity";
  strike: number | null;
  expiry: string | null;
  side: "buy" | "sell";
  quantity: number;
  entryDate: string;
  entryTime: string | null;
  entryPrice: number;
  exitDate: string;
  exitTime: string | null;
  exitPrice: number;
  exitReason: string;
  pnl: number;
  fees: number;
  /** The best and worst P&L while open, before fees; intraday runs only. */
  bestPnl: number | null;
  worstPnl: number | null;
  weekday: string;
  month: string;
  daysToExpiry: number | null;
}

export const ownOrders = (rows: Json[]): Json[] =>
  rows.map((row) => Object.fromEntries(ORDER_FIELDS.filter((field) => field in row).map((field) => [field, row[field]])));

/** Pair orders into round trips. A position still open at the end is not a trade yet. */
export function pair(rows: Json[]): Trade[] {
  let open = new Map<string, { orders: Json[]; fees: number; held: number }>();
  const done: Trade[] = [];
  let last: { orders: Json[]; fees: number; held: number } | undefined;
  const finish = () => {
    if (last && last.held === 0) {
      const contract = last.orders[0]!.contract as string;
      done.push(toTrade(contract, last.orders, last.fees));
      open.delete(contract);
    }
    last = undefined;
  };
  for (const row of rows) {
    if (row.kind === "fee") {
      if (last) last.fees += paise(row.cash);
      continue;
    }
    finish(); // the fee rows of a closing order come after it, so it is finished on the next order
    if (row.kind === "deposit") open = new Map(); // a new run begins: nothing is carried over from the one before
    if (!row.contract) continue;
    last = open.get(row.contract) ?? { orders: [], fees: 0, held: 0 };
    open.set(row.contract, last);
    last.orders.push(row);
    last.held += row.qty;
  }
  finish();
  return done;
}

function toTrade(contract: string, orders: Json[], fees: number): Trade {
  const first = orders[0]!;
  const last = orders.at(-1)!;
  const direction = Math.sign(first.qty);
  const opened = orders.filter((order) => order.qty * direction > 0);
  const closed = orders.filter((order) => order.qty * direction < 0);
  const parts = describe(contract);
  return {
    contract,
    ...parts,
    side: direction > 0 ? "buy" : "sell",
    quantity: units(opened),
    entryDate: first.date,
    entryTime: first.at ?? null,
    entryPrice: average(opened),
    exitDate: last.date,
    exitTime: last.at ?? null,
    exitPrice: average(closed),
    exitReason: last.reason ?? last.kind,
    pnl: (orders.reduce((sum, order) => sum + paise(order.cash), 0) + fees) / 100,
    fees: Math.abs(fees) / 100,
    bestPnl: extreme(closed, "max_favourable_paise", Math.max),
    worstPnl: extreme(closed, "max_adverse_paise", Math.min),
    weekday: new Date(`${first.date}T00:00:00Z`).toLocaleDateString("en-US", { weekday: "short", timeZone: "UTC" }),
    month: last.date.slice(0, 7),
    daysToExpiry: parts.expiry && Math.round((Date.parse(parts.expiry) - Date.parse(first.date)) / 86_400_000),
  } as Trade;
}

function describe(contract: string): Pick<Trade, "symbol" | "kind" | "strike" | "expiry"> {
  const [symbol = "", expiry = null, strike, type] = contract.split("|");
  if (type === "CE" || type === "PE") return { symbol, expiry, strike: Number(strike), kind: type === "CE" ? "call" : "put" };
  if (type === "XX") return { symbol, expiry, strike: null, kind: "future" };
  return { symbol, expiry: null, strike: null, kind: "equity" };
}

const paise = (rupees: string) => Math.round(Number(rupees) * 100);
const units = (orders: Json[]) => orders.reduce((sum, order) => sum + Math.abs(order.qty), 0);
const average = (orders: Json[]) =>
  Math.round((orders.reduce((sum, order) => sum + Number(order.price) * Math.abs(order.qty), 0) / units(orders)) * 1e4) / 1e4;

function extreme(orders: Json[], field: string, choose: (...values: number[]) => number): number | null {
  const values = orders.filter((order) => field in order).map((order) => order[field] as number);
  return values.length ? choose(...values) / 100 : null;
}
