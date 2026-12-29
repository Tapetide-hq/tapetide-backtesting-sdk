/** What to trade: `sell.call("ATM")`, `buy.put("OTM5")`, `sell.call(strike.premium(50))`. */
import type { Json } from "./transport.js";
import { plain } from "./words.js";

export type StrikeRule = { readonly rule: Json };
export type Strike = string | number | StrikeRule;
export interface Leg { side: string; type: string; [setting: string]: unknown }

const rule = (json: Json): StrikeRule => ({ rule: plain(json) });

/** Ways to pick a strike, beyond "ATM", "OTM2", "ITM1", "1.5%" and an exact number. */
export const strike = {
  /** The strike trading near a price. */
  premium: (rupees: number, settings: { pick?: "nearest" | "at_least" | "at_most"; tolerancePct?: number; strikes?: "otm" | "all" } = {}) =>
    rule({ premium: { target: rupees, pick: "nearest", ...settings } }),
  delta: (target: number, settings: { pick?: "nearest" | "at_least" | "at_most"; tolerance?: number } = {}) =>
    rule({ delta: { target, pick: "nearest", ...settings } }),
  /** Percent out of the money from the spot price. */
  percent: (away: number, settings: { round?: "nearest" | "otm" | "itm" } = {}) => rule({ offsetPctOfSpot: away, ...settings }),
  /** So many standard deviations away, from India VIX ("vix") or 30-day implied volatility ("iv30"). */
  expectedMove: (times = 1, { vol = "vix", horizonDays, round }: { vol?: "vix" | "iv30"; horizonDays?: number; round?: string } = {}) =>
    rule({ expectedMove: { k: times, vol, horizonDays }, round }),
  highestOi: (settings: { strikes?: "otm" | "all" } = {}) => rule({ oi: { pick: "highest", ...settings } }),
  maxPain: () => rule({ oi: { pick: "max_pain" } }),
};

interface OptionSettings { lots?: number; expiry?: Json; roll?: Json }

function side(name: "buy" | "sell") {
  const option = (type: string) => (at: Strike = "ATM", { lots = 1, ...rest }: OptionSettings = {}): Leg =>
    ({ side: name, type, lots, strike: toStrike(at), ...rest });
  return {
    call: option("call"),
    put: option("put"),
    future: ({ lots = 1 } = {}): Leg => ({ side: name, type: "future", lots }),
    /** Shares of the stock itself: a fixed number, or a percent of the account. */
    shares: (size: number | { capitalPct: number }): Leg =>
      ({ side: name, type: "equity", ...(typeof size === "number" ? { quantity: size } : { capitalPct: size.capitalPct }) }),
  };
}

export const buy = side("buy");
export const sell = side("sell");

function toStrike(at: Strike): Json {
  if (typeof at === "object") return at.rule;
  if (typeof at === "number") return { absolute: at };
  const text = at.toUpperCase().replaceAll(" ", "");
  const steps = /^(ATM|OTM|ITM)[+-]?(\d*)$/.exec(text);
  if (steps) {
    const count = Number(steps[2] || 0);
    if ((steps[1] === "ATM") === (count === 0)) return { moneyness: steps[1] === "ITM" ? -count : count };
  }
  const percent = /^(-?\d+(?:\.\d+)?)%$/.exec(text);
  if (percent) return { offset_pct_of_spot: Number(percent[1]) };
  throw new TypeError(`Unknown strike "${at}". Use "ATM", "OTM2", "ITM1", "1.5%", an exact strike such as 25000, or strike.premium(50).`);
}
