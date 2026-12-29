/**
 * Strategies: `intraday({...})`, `positional({...})`, `stock({...})` and `basket({...})`.
 *
 * Each returns a `Strategy`, which is only a description. Setting names are Tapetide's own in
 * camelCase, so anything in its field reference with no name here can go in `spec` or `request`.
 */
import type { Condition } from "./expressions.js";
import type { Leg } from "./legs.js";
import type { Json } from "./transport.js";
import { plain } from "./words.js";

export const INDICES = new Set(["NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "SENSEX", "BANKEX", "SENSEX50"]);
const EXPIRY_TAGS: Record<string, string> = { weekly: "W1", next_weekly: "W2", monthly: "M1", next_monthly: "M2" };

/** A strategy ready to test. Change settings with `.with({ stopLossPct: 30 })`. */
export class Strategy<Settings extends object = any> {
  readonly #build: (settings: Settings) => Json;
  readonly #request: Json;

  constructor(build: (settings: Settings) => Json, readonly settings: Settings) {
    this.#build = build;
    this.#request = build(settings);
  }

  /** Use a request in Tapetide's own JSON format, for example one an AI app wrote. */
  static fromRequest(request: Json): Strategy {
    return new Strategy((settings: Json) => structuredClone(settings), request);
  }

  /** A copy with some settings changed. The original stays as it was. */
  with(changes: Partial<Settings>): Strategy<Settings> {
    return new Strategy(this.#build, { ...this.settings, ...changes });
  }

  /** The exact JSON sent to Tapetide. Nothing else about the strategy leaves your computer. */
  toRequest(start: string, end: string): Json {
    return { ...structuredClone(this.#request), from: start, to: end };
  }
}

interface Common {
  /** The candle size rules read unless they say otherwise, such as "5m". */
  timeframe?: string;
  enterWhen?: Condition;
  exitWhen?: Condition;
  /** Opening equity in rupees. */
  capital?: number;
  /** More of Tapetide's `spec` fields, in its own names. */
  spec?: Json;
  /** More of Tapetide's top-level fields, in its own names. */
  request?: Json;
}

interface EntryRules {
  /** Trade a day only when this holds. */
  onlyWhen?: Condition;
  weekdays?: ("mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun")[];
  dteAtMost?: number;
  dteAtLeast?: number;
  dteBasis?: "calendar" | "trading";
  events?: Json[];
  slippage?: { pct: number } | { points: number };
  costModel?: string;
}

/** Stops, targets and position rules inside the day. */
export interface BarRules {
  maxEntriesPerSession?: number;
  stopLossPct?: number;
  stopLossPoints?: number;
  targetPct?: number;
  targetPoints?: number;
  targetRr?: number;
  trailStop?: boolean;
  stopToCost?: boolean;
  waitTradePct?: number;
  reentryAfterStop?: number;
  reentryStrike?: "same" | "reselect";
  reentryAtCost?: number;
  reentryUntil?: string;
  maxLossRupees?: number;
  takeProfitRupees?: number;
  profitLock?: { activateAtRupees: number; lockRupees: number; trailStepRupees?: number; trailLockRupees?: number };
  combinedPremium?: { stopPct?: number; stopPoints?: number; targetPct?: number; targetPoints?: number; trail?: boolean };
  underlyingExit?: Json;
  partialExit?: Json[];
  pyramid?: Json;
  carry?: { exitAt: string; maxSessions?: number };
  otherSides?: "cancel" | "after_close";
  signalUnderlying?: string;
  signalSeries?: "index" | "futures";
}

/** One of several alternative entries: whichever triggers first opens. */
export interface Side {
  name: string;
  legs: Leg[];
  enterWhen?: Condition;
  premiumWhen?: Json;
  exitWhen?: Condition;
  underlyingExit?: Json;
}

export interface IntradaySettings extends Common, EntryRules, BarRules {
  underlying: string;
  legs?: Leg[];
  sides?: Side[];
  /** IST clock time, such as "09:20". */
  entry: string;
  entryUntil?: string;
  exit?: string;
  /** "weekly" (default), "next_weekly", "monthly" or "next_monthly". */
  expiry?: string;
  /** Trade at that minute's "open" (default) or "close". */
  fill?: "open" | "close";
  sizing?: Json;
  source?: "rolling" | "contract";
}

export interface PositionalSettings extends Common, EntryRules {
  underlying: string;
  legs: Leg[];
  /** Run again on every weekly or monthly expiry in the period. */
  repeat?: "weekly" | "monthly";
  /** Or pin one expiry, YYYY-MM-DD. */
  expiry?: string;
  entrySession?: number;
  /** Close when this many days to expiry are left. */
  exitDte?: number;
  stopLossPct?: number;
  stopLossPoints?: number;
  targetPct?: number;
  targetPoints?: number;
  trailStop?: boolean;
  combinedPremium?: BarRules["combinedPremium"];
  mtm?: { stopRupees?: number; stopPctOfCapital?: number; targetRupees?: number; targetPctOfCapital?: number };
}

interface EquityRules extends Common {
  stopLossPct?: number;
  targetPct?: number;
  slippagePct?: number;
}

export interface StockSettings extends EquityRules { symbol: string; leg: Leg }

export interface BasketSettings extends EquityRules {
  /** Names, or weights in percent: `{ TCS: 60, INFY: 40 }`. */
  stocks?: string[] | Record<string, number>;
  /** Or an index's members, such as "NIFTY 50". */
  index?: string;
  rebalance?: "monthly" | "quarterly" | "none";
  weighting?: "equal" | "equal_held" | "fixed";
  marketWhen?: Condition;
  marketUnderlying?: string;
  conditionsOn?: "rebalance" | "daily";
}

/** Enter and leave within the day, on 1-minute prices (or hold overnight with `carry`). */
export const intraday = (settings: IntradaySettings) => new Strategy(buildIntraday, settings);
/** Hold for days, on daily prices. */
export const positional = (settings: PositionalSettings) => new Strategy(buildPositional, settings);
/** Buy one NSE stock or ETF on daily prices. Decided on the close, filled at the next open. */
export const stock = (settings: StockSettings) => new Strategy(buildStock, settings);
/** Hold several stocks and rebalance them. */
export const basket = (settings: BasketSettings) => new Strategy(buildBasket, settings);

function buildIntraday(settings: IntradaySettings): Json {
  const {
    underlying, legs, sides, entry, entryUntil, exit, expiry = "weekly", fill = "open", sizing, source, slippage, costModel,
    timeframe, enterWhen, exitWhen, onlyWhen, weekdays, dteAtMost, dteAtLeast, dteBasis, events, capital, spec, request, ...bar
  } = settings;
  if (!legs === !sides) throw new TypeError("Give either legs or sides.");
  const instrument = instrumentOf(underlying, legs ?? sides!.flatMap((side) => side.legs));
  const needsContract = instrument.startsWith("FUT") || bar.carry !== undefined;
  return finish(settings, {
    underlying: underlying.toUpperCase(),
    instrument,
    granularity: "intraday",
    intradayExpiry: EXPIRY_TAGS[expiry] ?? expiry,
    intradaySource: source ?? (needsContract ? "contract" : undefined),
    openingCapitalRupees: capital,
    costModel,
    spec: {
      legs,
      sides: sides?.map(({ enterWhen: entryWhen, ...side }) => ({ ...side, entryWhen })),
      bar: {
        ...bar, entryAtOrAfter: entry, entryAtOrBefore: entryUntil, exitAtOrAfter: exit, fill: `bar_${fill}`,
        entryWhen: enterWhen, exitWhen,
      },
      entry: { weekdays, dteAtMost, dteAtLeast },
      filters: { sessionWhen: onlyWhen, events },
      dteBasis, sizing, slippage,
    },
  });
}

function buildPositional(settings: PositionalSettings): Json {
  const {
    underlying, legs, repeat, expiry, entrySession, exitDte, slippage, costModel,
    timeframe, enterWhen, exitWhen, onlyWhen, weekdays, dteAtMost, dteAtLeast, dteBasis, events, capital, spec, request, ...levels
  } = settings;
  return finish({ timeframe: "1d", ...settings }, {
    underlying: underlying.toUpperCase(),
    instrument: instrumentOf(underlying, legs),
    granularity: "daily",
    expiry,
    expirySeries: { cycle: repeat },
    openingCapitalRupees: capital,
    costModel,
    spec: {
      legs,
      entry: { session: entrySession, when: enterWhen, weekdays, dteAtMost, dteAtLeast },
      exit: { ...levels, when: exitWhen, dteAtMost: exitDte },
      filters: { sessionWhen: onlyWhen, events },
      dteBasis, slippage,
    },
  });
}

function buildStock(settings: StockSettings): Json {
  refuseUnknown(settings, ["symbol", "leg"]);
  return finish({ timeframe: "1d", ...settings }, {
    underlying: settings.symbol.toUpperCase(),
    instrument: "EQ",
    openingCapitalRupees: settings.capital ?? 1_000_000,
    spec: { legs: [settings.leg], ...equityRules(settings) },
  });
}

function buildBasket(settings: BasketSettings): Json {
  refuseUnknown(settings, ["stocks", "index", "rebalance", "weighting", "marketWhen", "marketUnderlying", "conditionsOn"]);
  const { stocks, index, rebalance = "monthly", weighting, marketWhen, marketUnderlying, conditionsOn } = settings;
  if (!stocks === !index) throw new TypeError("Give either stocks or an index.");
  const lines = Array.isArray(stocks)
    ? stocks.map((symbol) => ({ symbol: symbol.toUpperCase() }))
    : stocks && Object.entries(stocks).map(([symbol, weightPct]) => ({ symbol: symbol.toUpperCase(), weightPct }));
  return finish({ timeframe: "1d", ...settings }, {
    underlying: "BASKET",
    instrument: "EQ",
    openingCapitalRupees: settings.capital ?? 1_000_000,
    spec: {
      basket: { stocks: lines, index, rebalance, weighting, marketWhen, marketUnderlying, conditionsOn },
      ...equityRules(settings),
    },
  });
}

const EQUITY_SETTINGS = ["timeframe", "enterWhen", "exitWhen", "capital", "spec", "request", "stopLossPct", "targetPct", "slippagePct"];

/** From JavaScript nothing else catches a misspelt setting, and a sweep over one would waste runs. */
function refuseUnknown(settings: object, own: string[]): void {
  const unknown = Object.keys(settings).filter((name) => ![...own, ...EQUITY_SETTINGS].includes(name));
  if (unknown.length) throw new TypeError(`Unknown setting: ${unknown.join(", ")}.`);
}

const equityRules = ({ enterWhen, exitWhen, stopLossPct, targetPct, slippagePct }: EquityRules) => ({
  entry: { when: enterWhen },
  exit: { when: exitWhen, stopLossPct, targetPct },
  slippage: { pct: slippagePct },
});

function instrumentOf(underlying: string, legs: Leg[]): string {
  const family = legs.some((leg) => leg.type === "future") ? "FUT" : "OPT";
  return family + (INDICES.has(underlying.toUpperCase()) ? "IDX" : "STK");
}

function finish(settings: Common, request: Json): Json {
  const built = plain(request, settings.timeframe);
  const withSpec = merge(built, plain({ spec: settings.spec }, settings.timeframe));
  return merge(withSpec, plain(settings.request ?? {}, settings.timeframe));
}

function merge(base: Json, extra: Json): Json {
  const isObject = (value: unknown) => typeof value === "object" && value !== null && !Array.isArray(value);
  const out = { ...base };
  for (const [key, value] of Object.entries(extra)) out[key] = isObject(value) && isObject(out[key]) ? merge(out[key], value) : value;
  return out;
}
