"""Errors the SDK raises. Catch `BacktestError` for all of them, or branch on the class."""

from __future__ import annotations

import re
from typing import Any


class BacktestError(Exception):
    """Base class. `kind` is a stable word for code to branch on.

    `run_id` names the run that was already started, if there is one: `client.get_run(run_id)`
    picks it up again without starting a second. `finished` holds the results that a sweep or a
    split run had completed before the error.
    """

    kind = "error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message
        self.run_id: str | None = None
        self.finished: list[Any] = []


class AuthenticationError(BacktestError):
    """No token, or Tapetide did not accept it."""

    kind = "authentication"


class PlanRequired(BacktestError):
    """The account cannot run this one. The message says why."""

    kind = "plan_required"


class DailyLimitReached(BacktestError):
    """No backtests left today. `resets_at` is an ISO time in UTC, when known."""

    kind = "daily_limit"

    def __init__(self, message: str):
        super().__init__(message)
        found = re.search(r"resets_at=(\S+)", message)
        self.resets_at = found.group(1) if found else None


class InvalidStrategy(BacktestError):
    """The strategy cannot run as written. `problems` lists every reason. Nothing was charged."""

    kind = "invalid_strategy"

    def __init__(self, message: str, problems: list[str] | None = None):
        super().__init__(message)
        self.problems = problems or [message]


class ServerBusy(BacktestError):
    """Too many runs or requests at once. Nothing was charged; try again shortly."""

    kind = "busy"


class RunFailed(BacktestError):
    """The backtest started but did not finish."""

    kind = "run_failed"


class RunNotFound(BacktestError):
    """The run does not exist, was deleted, or its results are past the 24 hours they are kept."""

    kind = "not_found"


class ConnectionFailed(BacktestError):
    """Tapetide could not be reached, or did not answer in time."""

    kind = "connection"


_RULES: list[tuple[type[BacktestError], tuple[str, ...]]] = [
    (DailyLimitReached, ("daily backtest run limit", "backtests a day", "daily limit", "resets_at=", "the count starts again")),
    (
        PlanRequired,
        (
            "paid plans only",
            "upgrade your plan",
            "subscription is",
            "not included in this account",
            "history limit",
            "switched off for free accounts",
        ),
    ),
    (ServerBusy, ("engine busy", "parallel-run limit", "too many requests", "retry_after_seconds")),
    (ConnectionFailed, ("temporarily unavailable", "try again in a moment")),
    (RunNotFound, ("run not found",)),
]


def from_message(message: str) -> BacktestError:
    """Turn Tapetide's sentence into the right error class."""
    lowered = message.lower()
    for error, phrases in _RULES:
        if any(phrase in lowered for phrase in phrases):
            return error(message)
    return InvalidStrategy(message)
