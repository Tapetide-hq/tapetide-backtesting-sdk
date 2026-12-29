import type { Result } from "./result.js";

/** Errors the SDK throws. Check `instanceof`, or branch on `kind`. */
export type ErrorKind =
  | "authentication" | "plan_required" | "daily_limit" | "invalid_strategy" | "busy" | "run_failed" | "not_found" | "connection";

export class BacktestError extends Error {
  /** The run that was already started, if there is one: `client.getRun(runId)` picks it up without starting a second. */
  runId: string | null = null;
  /** Results a sweep or a split run had completed before the error. */
  finished: Result[] = [];

  constructor(message: string, readonly kind: ErrorKind) {
    super(message);
    this.name = new.target.name;
  }
}

/** No token, or Tapetide did not accept it. */
export class AuthenticationError extends BacktestError {
  constructor(message: string) { super(message, "authentication"); }
}
/** The account cannot run this one. The message says why. */
export class PlanRequired extends BacktestError {
  constructor(message: string) { super(message, "plan_required"); }
}
/** No backtests left today. `resetsAt` is an ISO time in UTC, when known. */
export class DailyLimitReached extends BacktestError {
  readonly resetsAt: string | null;
  constructor(message: string) {
    super(message, "daily_limit");
    this.resetsAt = /resets_at=(\S+)/.exec(message)?.[1] ?? null;
  }
}
/** The strategy cannot run as written. `problems` lists every reason. Nothing was charged. */
export class InvalidStrategy extends BacktestError {
  constructor(message: string, readonly problems: string[] = [message]) { super(message, "invalid_strategy"); }
}
/** Too many runs or requests at once. Nothing was charged; try again shortly. */
export class ServerBusy extends BacktestError {
  constructor(message: string) { super(message, "busy"); }
}
/** The backtest started but did not finish. */
export class RunFailed extends BacktestError {
  constructor(message: string) { super(message, "run_failed"); }
}
/** The run does not exist, was deleted, or its results are past the 24 hours they are kept. */
export class RunNotFound extends BacktestError {
  constructor(message: string) { super(message, "not_found"); }
}
/** Tapetide could not be reached, or did not answer in time. */
export class ConnectionFailed extends BacktestError {
  constructor(message: string) { super(message, "connection"); }
}

const RULES: [new (message: string) => BacktestError, string[]][] = [
  [DailyLimitReached, ["daily backtest run limit", "backtests a day", "daily limit", "resets_at=", "the count starts again"]],
  [PlanRequired, ["paid plans only", "upgrade your plan", "subscription is", "not included in this account", "history limit", "switched off for free accounts"]],
  [ServerBusy, ["engine busy", "parallel-run limit", "too many requests", "retry_after_seconds"]],
  [ConnectionFailed, ["temporarily unavailable", "try again in a moment"]],
  [RunNotFound, ["run not found"]],
];

/** Turn Tapetide's sentence into the right error class. */
export function fromMessage(message: string): BacktestError {
  const lowered = message.toLowerCase();
  for (const [Kind, phrases] of RULES) if (phrases.some((phrase) => lowered.includes(phrase))) return new Kind(message);
  return new InvalidStrategy(message);
}
