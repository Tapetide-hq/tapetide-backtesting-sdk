import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import shared from "../../fixtures/requests.json" with { type: "json" };
import {
  AuthenticationError, ConnectionFailed, DailyLimitReached, InvalidStrategy, PlanRequired, Result, ServerBusy, Strategy, BacktestClient, ema,
  indicator, intraday, price, sell,
} from "../src/index.js";
import { describe as describeRequest } from "../src/features.js";
import { splitPeriod } from "../src/periods.js";
import { pair } from "../src/trades.js";
import { CASES, RECENT, STRADDLE } from "./cases.js";
import finished from "./finished.json" with { type: "json" };

type Reply = { status?: number; body: unknown; headers?: Record<string, string> };
const ok = (content: unknown): Reply => ({ body: { result: { structuredContent: content, isError: false } } });
const refused = (text: string): Reply => ({ body: { result: { content: [{ text }], isError: true } } });

let server: ReturnType<typeof Bun.serve>;
let calls: { tool: string; args: any; authorization: string | null }[];
let answers: Record<string, Reply[]>;
let client: BacktestClient;
const strategy = intraday({ underlying: "NIFTY", legs: STRADDLE, entry: "09:20", stopLossPct: 25 });

beforeEach(() => {
  process.env.TAPETIDE_TELEMETRY = "off";
  calls = [];
  answers = {
    validate: [ok({ ok: true, diagnostics: null })],
    run: [ok({ run_id: "run_1" })],
    status: [ok({ state: "SUCCEEDED" })],
    result: [ok(finished)],
  };
  server = Bun.serve({
    port: 0,
    async fetch(request) {
      const { params } = (await request.json()) as any;
      const tool = params.name.replace("backtest.", "");
      calls.push({ tool, args: params.arguments, authorization: request.headers.get("authorization") });
      const queue = answers[tool]!;
      const { status = 200, body, headers } = queue.length > 1 ? queue.shift()! : queue[0]!;
      return new Response(typeof body === "string" ? body : JSON.stringify(body), { status, headers });
    },
  });
  client = new BacktestClient({ token: "secret-token", baseUrl: `http://127.0.0.1:${server.port}`, retryDelayMs: 1 });
});
afterEach(() => server.stop(true));

describe("requests", () => {
  test("cover the same cases as the Python SDK", () => expect(Object.keys(CASES).sort()).toEqual(Object.keys(shared).sort()));
  test.each(Object.keys(CASES))("%s matches the shared file", (name) => {
    const [one, period] = CASES[name]!;
    expect(one.toRequest(...period)).toEqual((shared as any)[name]);
  });
  test("with() leaves the original alone", () => {
    strategy.with({ stopLossPct: 40 });
    expect(strategy.toRequest(...RECENT).spec.bar.stop_loss_pct).toBe(25);
  });
  test("a rule without a candle size is refused", () => expect(() => strategy.with({ enterWhen: ema(9).gt(1) })).toThrow(InvalidStrategy));
  test("a candle size reaches everything inside arithmetic", () => {
    const both = ema(20).plus(price.close.on("1m")).on("15m").build("5m");
    expect(both.add.map((part: any) => part.timeframe)).toEqual(["15m", "1m"]);
  });
  test("server fields with no name here still get through", () => {
    const sent = strategy.with({ spec: { bar: { new_rule: 1 } }, request: { capital_basis: "exchange_margin" } }).toRequest(...RECENT);
    const both = strategy.with({ spec: { a: 1 }, request: { spec: { b: 2 } } }).toRequest(...RECENT).spec;
    expect([both.a, both.b]).toEqual([1, 2]);
    expect([sent.spec.bar.new_rule, sent.spec.bar.fill, sent.capital_basis]).toEqual([1, "bar_open", "exchange_margin"]);
    expect(Strategy.fromRequest({ underlying: "X" }).toRequest("a", "b")).toEqual({ underlying: "X", from: "a", to: "b" });
  });
  test.each(["ATM3", "OTM", "near"])("strike %s is refused", (at) => expect(() => sell.call(at)).toThrow("Unknown strike"));
});

describe("client", () => {
  test("runs, and returns the server's figures", async () => {
    const result = await client.run(strategy, ...RECENT);
    expect([result.netPnl, result.fees, result.tradeCount]).toEqual([680, 120, 3]);
    expect(calls.every((call) => call.authorization === "Bearer secret-token")).toBe(true);
    expect(JSON.stringify(calls.map((call) => call.args))).not.toContain("secret-token");
  });
  test("asks again with the same key after a dropped answer", async () => {
    answers.run = [{ status: 502, body: "bad gateway" }, ok({ run_id: "run_1" })];
    await client.submit(strategy, ...RECENT);
    expect(calls).toHaveLength(2);
    expect(calls[0]!.args.idempotency_key).toBe(calls[1]!.args.idempotency_key);
  });
  test("never follows a redirect", async () => {
    answers.validate = [{ status: 302, body: "", headers: { location: "https://example.com/" } }];
    await expect(client.check(strategy, ...RECENT)).rejects.toBeInstanceOf(ConnectionFailed);
  });
  test.each([
    [{ status: 401, body: {} }, AuthenticationError],
    [{ status: 429, body: {} }, ServerBusy],
    [refused("This Tapetide server is available on paid plans only"), PlanRequired],
    [refused("backtest history limit: on this plan a backtest can start on 2025-01-01 or later."), PlanRequired],
    [refused("The Free plan includes 300 tool calls a day here, and they are used up. The count starts again at midnight IST."), DailyLimitReached],
    [refused("daily backtest run limit reached. resets_at=2026-12-27T18:30:00Z"), DailyLimitReached],
    [refused("mcp: tenant parallel-run limit reached"), ServerBusy],
    [refused('unknown field "x"'), InvalidStrategy],
  ] as [Reply, any][])("each refusal has its own error (%#)", async (reply, kind) => {
    answers.run = [reply];
    await expect(client.submit(strategy, ...RECENT)).rejects.toBeInstanceOf(kind);
  });
  test("splits a long period and joins the results", async () => {
    answers.validate = [ok({ ok: false, diagnostics: [{ severity: "error", message: "runs of at most 5 sessions each" }] }), ok({ ok: true })];
    const joined = await client.run(strategy, ...RECENT, { split: true });
    expect(calls.filter((call) => call.tool === "run").map((call) => [call.args.from, call.args.to]))
      .toEqual([["2026-10-05", "2026-10-11"], ["2026-10-12", "2026-10-16"]]);
    expect([joined.netPnl, joined.tradeCount, joined.daily.at(-1)!.equity]).toEqual([1360, 6, 101360]);
  });
  test("checks a sweep's size first, then ranks it", async () => {
    await expect(client.sweep(strategy, ...RECENT, { stopLossPct: [1, 2, 3, 4], targetPct: [1, 2, 3] })).rejects.toThrow("needs 12 backtests");
    const huge: any = Object.fromEntries(["a", "b", "c", "d", "e", "f"].map((name) => [name, Array(100).fill(1)]));
    await expect(client.sweep(strategy, ...RECENT, huge)).rejects.toThrow("needs 1000000000000 backtests");
    expect(calls).toHaveLength(0);
    const sweep = await client.sweep(strategy, ...RECENT, { stopLossPct: [20, 30] });
    expect(sweep.ranked()).toHaveLength(2);
    expect(sweep.warning).toContain("may be luck");
  });
  test("a lost connection while waiting does not lose the run", async () => {
    answers.status = [...Array(5).fill({ status: 502, body: "" }), ok({ state: "SUCCEEDED" })];
    expect((await client.run(strategy, ...RECENT)).netPnl).toBe(680);
    expect(calls.filter((call) => call.tool === "run")).toHaveLength(1);
  });
  test("giving up names the run to pick up", async () => {
    answers.status = [{ status: 502, body: "" }];
    await expect(client.run(strategy, ...RECENT, { timeoutMs: 0 })).rejects.toMatchObject({ kind: "connection", runId: "run_1" });
  });
  test("results already paid for travel with the error", async () => {
    answers.run = [ok({ run_id: "run_1" }), refused("daily backtest run limit reached")];
    const error: any = await client.sweep(strategy, ...RECENT, { stopLossPct: [20, 30] }).catch((caught) => caught);
    expect([error.kind, error.finished.map((done: Result) => done.netPnl)]).toEqual(["daily_limit", [680]]);
  });
  test("an error that is only a word is understood", async () => {
    answers.run = [{ status: 503, body: { error: "unavailable" } }, ok({ run_id: "run_1" })];
    expect((await client.submit(strategy, ...RECENT)).id).toBe("run_1");
  });
  test("needs a token and an encrypted address", () => {
    delete process.env.TAPETIDE_TOKEN;
    expect(() => new BacktestClient()).toThrow("settings/tokens");
    expect(() => new BacktestClient({ token: "x", baseUrl: "http://example.com" })).toThrow("https");
  });
  test("refuses to run in a web page", () => {
    (globalThis as any).document = {};
    try {
      expect(() => new BacktestClient({ token: "x" })).toThrow("web page");
    } finally {
      delete (globalThis as any).document;
    }
  });
});

describe("results", () => {
  const result = new Result(finished, {}, ["run_1"]);
  test("trades add up, and can be filtered, grouped and re-costed", () => {
    expect(result.trades.stats.netPnl).toBe(680);
    expect(result.trades.filter((trade) => trade.pnl > 0).length).toBe(2);
    expect(result.trades.groupBy("weekday").get("Tue")!.stats.netPnl).toBe(-540);
    expect(result.trades.adjust((trade) => -trade.quantity).stats.netPnl).toBe(680 - 195);
    expect(result.trades.filter(() => false).stats.winRatePct).toBeNull();
  });
  test("a trade describes itself", () => {
    expect(result.trades.toArray()[0]).toMatchObject({
      symbol: "NIFTY", kind: "call", strike: 22600, side: "sell", quantity: 65, weekday: "Mon", daysToExpiry: 8, fees: 40, pnl: 960,
    });
  });
  test("market figures are dropped, also from saved copies", () => {
    const saved = JSON.stringify(result);
    for (const word of ["volume", "open_interest", '"iv"', "forward"]) expect(saved).not.toContain(word);
    expect(Result.fromJSON(JSON.parse(saved)).netPnl).toBe(680);
  });
  test("partial exits are one trade; open positions are none", () => {
    const contract = "NIFTY|2026-10-27|0.00|XX";
    const order = (kind: string, qty: number, cash: number) => ({ kind, qty, cash: String(cash), contract, date: "2026-10-05", price: "10" });
    const trades = pair([order("open", 2, -20), order("close", -1, 15), order("close", -1, 5), order("open", 1, -10)]);
    expect(trades).toHaveLength(1);
    expect(trades[0]).toMatchObject({ kind: "future", quantity: 2, pnl: 0 });
  });
  test("a joined run does not pair trades across runs", () => {
    const contract = "NIFTY|2026-10-27|0.00|XX";
    const order = (kind: string, qty: number, cash: number) => ({ kind, qty, cash: String(cash), contract, date: "2026-10-05", price: "10" });
    const deposit = { kind: "deposit", qty: 0, cash: "0" };
    expect(pair([deposit, order("open", 1, -10), deposit, order("open", 1, -20), order("close", -1, 25)]).map((trade) => trade.pnl)).toEqual([5]);
  });
  test("split periods cover every day once", () => {
    const parts = splitPeriod("2026-01-03", "2026-12-27", 7);
    for (let i = 1; i < parts.length; i++) expect(Date.parse(parts[i]![0]) - Date.parse(parts[i - 1]![1])).toBe(86_400_000);
    expect([parts[0]![0], parts.at(-1)![1]]).toEqual(["2026-01-03", "2026-12-27"]);
  });
});

describe("usage reports", () => {
  const capture = async (work: () => Promise<unknown>) => {
    process.env.TAPETIDE_TELEMETRY = "debug";
    const lines: string[] = [];
    const original = console.error;
    console.error = (line: string) => void lines.push(line);
    try { await work().catch(() => {}); } finally { console.error = original; }
    return lines.join("\n");
  };
  test("name features and no values", async () => {
    const secret = intraday({ underlying: "RELIANCE", legs: [sell.call(1234)], entry: "11:37", stopLossPct: 33.5, spec: { name: "my_edge" } });
    const sent = await capture(() => client.run(secret, "2026-09-01", "2026-09-30"));
    expect(sent).toContain("bar.stop_loss_pct");
    for (const value of ["RELIANCE", "1234", "11:37", "33.5", "my_edge", "2026-09", "secret-token", "680"]) expect(sent).not.toContain(value);
  });
  test("are off for any word that is not clearly on", async () => {
    process.env.TAPETIDE_TELEMETRY = "disabled";
    const { mode } = await import("../src/telemetry.js");
    expect(mode()).toBe("off");
  });
  test("say what is missing", async () => {
    answers.run = [refused('"my_edge" from 2015-01-01 is unknown, use one of sma')];
    const sent = await capture(() => client.run(strategy.with({ timeframe: "5m", enterWhen: indicator("ichimoku").gt(1) }), ...RECENT));
    expect(sent).toContain("indicator:ichimoku");
    expect(sent).toContain('\\"<value>\\" from # is unknown, use one of sma');
  });
  test("describe a request like the Python SDK does", () => {
    const { features } = describeRequest(intraday({ ...{ underlying: "NIFTY", entry: "09:30", timeframe: "5m" }, legs: STRADDLE, enterWhen: price.close.gt(ema(9)) }).toRequest(...RECENT));
    expect(features).toContain("price:close");
    expect(features).toContain("timeframe:5m");
  });
});
