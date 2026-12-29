/**
 * Trading rules: `ema(9).crossesAbove(ema(21)).and(rsi(14).lt(70))`.
 *
 * An expression describes a rule and reads no price itself. The backtest decides it bar by bar,
 * without looking ahead.
 */
import { InvalidStrategy } from "./errors.js";
import type { Json } from "./transport.js";

export type Value = Operand | number;

interface OperandParts {
  node: Json;
  timeframe?: string;
  needsTimeframe?: boolean;
  args?: Operand[];
  condition?: Condition;
  extra?: Json;
}

/** A value a rule can read: a price, an indicator, a level, or arithmetic on them. */
export class Operand {
  constructor(private readonly parts: OperandParts) {}

  /** Read this on another candle size, such as "15m" or "1d". */
  on(timeframe: string): Operand { return new Operand({ ...this.parts, timeframe }); }
  /** The value this many completed candles earlier. */
  ago(bars: number): Operand { return this.with({ bars_ago: bars }); }
  /** Read an option's premium instead of the underlying: "leg_1" or "combined_premium". */
  of(source: string): Operand { return this.with({ of: source }); }
  /** This value moved by a percent. */
  shiftPct(percent: number): Operand { return this.with({ offset_pct: percent }); }
  /** This value moved by a number of points. */
  shiftPoints(points: number): Operand { return this.with({ offset_points: points }); }

  gt(other: Value): Condition { return compare(this, "gt", other); }
  gte(other: Value): Condition { return compare(this, "gte", other); }
  lt(other: Value): Condition { return compare(this, "lt", other); }
  lte(other: Value): Condition { return compare(this, "lte", other); }
  crossesAbove(other: Value): Condition { return compare(this, "crosses_above", other); }
  crossesBelow(other: Value): Condition { return compare(this, "crosses_below", other); }

  plus(other: Value): Operand { return arithmetic("add", this, other); }
  minus(other: Value): Operand { return arithmetic("sub", this, other); }
  times(factor: number): Operand { return arithmetic("mul", this, factor); }
  dividedBy(other: Value): Operand { return arithmetic("ratio", this, other); }
  abs(): Operand { return new Operand({ node: { abs: null }, args: [this] }); }

  /** The JSON Tapetide reads. `timeframe` fills in operands that did not name one. */
  build(timeframe?: string): Json {
    const { node, args, condition, extra } = this.parts;
    if (args) {
      const name = Object.keys(node)[0]!;
      const values = args.map((arg) => arg.build(this.parts.timeframe ?? timeframe));
      return { [name]: name === "abs" ? values[0] : values };
    }
    const out: Json = { ...node };
    if (this.parts.needsTimeframe) out.timeframe = this.parts.timeframe ?? need(timeframe);
    if (condition) out["when_first" in out ? "when_first" : "when_last"] = condition.build(timeframe);
    return { ...out, ...extra };
  }

  private with(extra: Json): Operand {
    if (this.parts.args) throw new TypeError("Apply this to the price or indicator itself, not to the result of arithmetic.");
    return new Operand({ ...this.parts, extra: { ...this.parts.extra, ...extra } });
  }
}

/** A rule that is true or false on a completed candle. Combine with `.and()`, `.or()` and `.not()`. */
export class Condition {
  constructor(private readonly make: (timeframe?: string) => Json, private readonly joined?: { by: "all" | "any"; parts: Condition[] }) {}

  and(...others: Condition[]): Condition { return this.join("all", others); }
  or(...others: Condition[]): Condition { return this.join("any", others); }
  not(): Condition { return new Condition((timeframe) => ({ not: this.build(timeframe) })); }
  build(timeframe?: string): Json { return this.make(timeframe); }

  private join(by: "all" | "any", others: Condition[]): Condition {
    const parts = [this, ...others].flatMap((one) => (one.joined?.by === by ? one.joined.parts : [one]));
    return new Condition((timeframe) => ({ [by]: parts.map((part) => part.build(timeframe)) }), { by, parts });
  }
}

/** How far `a` is above `b`, in percent: 100 x (a - b) / b. */
export const pctDiff = (a: Operand, b: Value): Operand => arithmetic("pct_diff", a, b);

export function need(timeframe?: string): string {
  if (timeframe) return timeframe;
  throw new InvalidStrategy('Say which candles to read: pass timeframe: "5m" to the strategy, or use .on("5m") on this rule.');
}

const operand = (value: Value): Operand => (typeof value === "number" ? new Operand({ node: { const: value } }) : value);

const arithmetic = (name: string, a: Value, b: Value) => new Operand({ node: { [name]: null }, args: [operand(a), operand(b)] });

const compare = (left: Operand, op: string, right: Value) =>
  new Condition((timeframe) => ({ left: left.build(timeframe), op, right: operand(right).build(timeframe) }));
