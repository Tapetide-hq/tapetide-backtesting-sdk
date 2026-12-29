import { randomUUID } from "node:crypto";
import { AuthenticationError, ConnectionFailed, InvalidStrategy, RunFailed, ServerBusy, BacktestError } from "./errors.js";
import { describe } from "./features.js";
import { join, splitPeriod } from "./periods.js";
import { Result } from "./result.js";
import type { Strategy } from "./strategy.js";
import { Sweep, combinations } from "./sweep.js";
import * as telemetry from "./telemetry.js";
import { DEFAULT_URL, TOKEN_HELP, Transport, sleep, type Json } from "./transport.js";

const SILENCE_ALLOWED_MS = 300_000; // without an answer, before wait() gives up

export interface BacktestClientOptions {
  /** Default: the TAPETIDE_TOKEN environment variable. */
  token?: string;
  baseUrl?: string;
  /** For one request, not for a whole backtest. */
  timeoutMs?: number;
  /** Anonymous usage reports; see telemetry.ts for exactly what is sent. */
  telemetry?: boolean;
  /** The first pause before asking again after a dropped connection. */
  retryDelayMs?: number;
}

export interface WaitOptions {
  timeoutMs?: number;
  onStatus?: (status: Json) => void;
}

/** Whether a strategy can run. `problems` says what to change. */
export interface Check { ok: boolean; problems: string[]; notes: string[] }

/** A backtest that was started. Its result can be fetched for 24 hours. */
export class Run {
  constructor(private readonly transport: Transport, readonly id: string, readonly request: Json) {}

  /** `state` is QUEUED, RUNNING, SUCCEEDED, FAILED or CANCELLED; `queue` says how long the wait is. */
  status(): Promise<Json> { return this.transport.call("status", { run_id: this.id }); }
  async cancel(): Promise<void> { await this.transport.call("cancel", { run_id: this.id }); }

  /** Wait for the backtest and return its result. */
  async wait({ timeoutMs = 1_800_000, onStatus }: WaitOptions = {}): Promise<Result> {
    const deadline = Date.now() + timeoutMs;
    let silentSince: number | null = null;
    for (let pause = 1000; ; pause = Math.min(pause * 1.3, 5000)) {
      const status = await this.#poll();
      if (status instanceof Result) return status;
      if (status instanceof BacktestError) {
        // The run goes on without us, so a dropped connection is waited out, not given up on.
        silentSince ??= Date.now();
        if (Date.now() - silentSince > SILENCE_ALLOWED_MS || Date.now() + pause > deadline) {
          throw this.#named(new ConnectionFailed(`${status.message} Run ${this.id} may still finish: ${this.#pickUp}`));
        }
      } else {
        silentSince = null;
        if (status.state !== "QUEUED" && status.state !== "RUNNING") {
          throw this.#named(new RunFailed(status.failure_reason || `The backtest ended as ${String(status.state).toLowerCase()}.`));
        }
        onStatus?.(status);
        if (Date.now() + pause > deadline) throw this.#named(new RunFailed(`Run ${this.id} is still going. ${this.#pickUp}`));
      }
      await sleep(pause);
    }
  }

  /** The result, or the status while there is none, or the passing error that stopped us from asking. */
  async #poll(): Promise<Result | Json | BacktestError> {
    try {
      const status = await this.status();
      if (status.state !== "SUCCEEDED") return status;
      return new Result(await this.transport.call("result", { run_id: this.id }), this.request, [this.id]);
    } catch (error) {
      if (error instanceof ConnectionFailed || error instanceof ServerBusy) return error;
      throw error;
    }
  }

  get #pickUp(): string { return `use client.getRun("${this.id}").wait() instead of starting it again.`; }

  #named(error: BacktestError): BacktestError {
    error.runId = this.id;
    return error;
  }
}

/** Connects with your token. */
export class BacktestClient {
  readonly #transport: Transport;

  constructor(options: BacktestClientOptions = {}) {
    if ("document" in globalThis) {
      throw new AuthenticationError("Do not use the Tapetide Backtesting SDK in a web page: every visitor could read your token. Call it from your server.");
    }
    const token = (options.token ?? process.env.TAPETIDE_TOKEN ?? "").trim();
    if (!token) throw new AuthenticationError(`No token. ${TOKEN_HELP}`);
    this.#transport = new Transport(token, options.baseUrl ?? DEFAULT_URL, options.timeoutMs ?? 90_000, options.retryDelayMs);
    if (options.telemetry === false) telemetry.setEnabled(false);
  }

  /** Check a strategy without running it. */
  async check(strategy: Strategy, start: string, end: string): Promise<Check> {
    const request = strategy.toRequest(start, end);
    const check = await this.#check(request);
    telemetry.report("checked", { ok: check.ok, refusal: reason(check.problems[0], request), ...describe(request) });
    return check;
  }

  /** Start a backtest and return at once. */
  submit(strategy: Strategy, start: string, end: string): Promise<Run> {
    return this.#submit(strategy.toRequest(start, end));
  }

  /**
   * Run a backtest and wait for the result.
   *
   * 1-minute tests have a longest period per run. With `split: true` a longer one becomes several
   * runs, joined into one result.
   */
  async run(strategy: Strategy, start: string, end: string, options: WaitOptions & { split?: boolean } = {}): Promise<Result> {
    const requests = options.split ? await this.#parts(strategy, start, end) : [strategy.toRequest(start, end)];
    const results = await this.#runAll(requests, options, options.split ? "split" : "run");
    return results.length === 1 ? results[0]! : join(results, strategy.toRequest(start, end));
  }

  /**
   * Run every combination of some settings: `{ stopLossPct: [20, 30, 40] }`. Each combination is
   * a backtest of its own. More than `maxRuns` is refused before anything starts.
   */
  async sweep<Settings extends object>(
    strategy: Strategy<Settings>, start: string, end: string,
    grid: { [Name in keyof Settings]?: Settings[Name][] },
    { maxRuns = 10, ...options }: WaitOptions & { maxRuns?: number } = {},
  ): Promise<Sweep> {
    const needed = Object.values(grid as Record<string, unknown[]>).reduce((total, values) => total * values.length, 1);
    if (needed > maxRuns) throw new InvalidStrategy(`This sweep needs ${needed} backtests. Make the grid smaller, or pass maxRuns: ${needed}.`);
    const choices = combinations(grid as Record<string, unknown[]>);
    const versions = choices.map((settings) => ({ settings, request: strategy.with(settings as Partial<Settings>).toRequest(start, end) }));
    await this.#requireValid(versions.map(({ settings, request }) => [JSON.stringify(settings), request]));
    telemetry.report("sweep", { settings: Object.keys(grid).sort(), runs: choices.length });
    const results = await this.#runAll(versions.map(({ request }) => request), options, "sweep");
    return new Sweep(choices.map((settings, index) => ({ settings, result: results[index]! })));
  }

  /** Pick up a run started earlier, or somewhere else, by its id. */
  getRun(runId: string): Run { return new Run(this.#transport, runId, {}); }

  /** Which dates can be tested. Dates and counts only, no prices. */
  coverage(underlying: string, instrument?: string): Promise<Json> {
    return this.#transport.call("data_coverage", { underlying: underlying.toUpperCase(), ...(instrument ? { instrument } : {}) });
  }

  /** How many runs you may have going at once, and how long results are kept. */
  limits(): Promise<Json> { return this.#transport.call("plan", {}); }

  /** Tell the Tapetide team what is missing. Sends this text and nothing else about you. */
  requestFeature(text: string): void { telemetry.report("feature_requested", { text: text.slice(0, 2000) }); }

  async #check(request: Json): Promise<Check> {
    const answer = await this.#transport.call("validate", request);
    const found: Json[] = answer.diagnostics ?? [];
    const messages = (error: boolean) => found.filter((item) => (item.severity === "error") === error).map((item) => item.message);
    return { ok: Boolean(answer.ok), problems: messages(true), notes: messages(false) };
  }

  async #submit(request: Json): Promise<Run> {
    const answer = await this.#transport.call("run", { ...request, idempotency_key: request.idempotency_key ?? randomUUID() });
    return new Run(this.#transport, answer.run_id, request);
  }

  async #parts(strategy: Strategy, start: string, end: string): Promise<Json[]> {
    const request = strategy.toRequest(start, end);
    const { problems } = await this.#check(request);
    const limit = problems.length === 1 ? /at most (\d+) sessions/.exec(problems[0]!) : null;
    if (!limit) return [request]; // short enough, or wrong in a way that splitting does not help
    const parts = splitPeriod(start, end, Number(limit[1])).map(([from, to]): [string, Json] => [`${from} to ${to}`, strategy.toRequest(from, to)]);
    await this.#requireValid(parts);
    return parts.map(([, part]) => part);
  }

  /** Every run is checked before the first one starts, so a mistake costs nothing. */
  async #requireValid(requests: [name: string, request: Json][]): Promise<void> {
    for (const [name, request] of requests) {
      const check = await this.#check(request);
      if (!check.ok) throw new InvalidStrategy(`${name}: ${check.problems[0]}`, check.problems);
    }
  }

  async #runAll(requests: Json[], options: WaitOptions, source: string): Promise<Result[]> {
    const results: Result[] = [];
    for (const request of requests) {
      try {
        results.push(await this.#measured(request, options, source));
      } catch (error) {
        if (error instanceof BacktestError) error.finished = results;
        throw error;
      }
    }
    return results;
  }

  async #measured(request: Json, options: WaitOptions, source: string): Promise<Result> {
    const started = Date.now();
    let error: BacktestError | undefined;
    try {
      return await (await this.#submit(request)).wait(options);
    } catch (caught) {
      if (caught instanceof BacktestError) error = caught;
      throw caught;
    } finally {
      telemetry.report("run", {
        ok: !error, error: error?.kind ?? null, refusal: reason(error?.message, request),
        seconds: Math.round((Date.now() - started) / 1000), source, ...describe(request),
      });
    }
  }
}

const reason = (message: string | undefined, request: Json) => (message ? telemetry.scrub(message, request) : null);
