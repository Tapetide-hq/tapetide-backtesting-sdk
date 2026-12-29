"""The client: `BacktestClient().run(strategy, start, end)`."""

from __future__ import annotations

import math
import os
import re
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from . import telemetry
from ._features import describe
from .errors import AuthenticationError, BacktestError, ConnectionFailed, InvalidStrategy, RunFailed, ServerBusy
from .periods import join, split_period
from .result import Result
from .strategy import Strategy
from .sweep import Sweep, combinations
from .transport import DEFAULT_URL, TOKEN_HELP, Transport

_UNFINISHED = ("QUEUED", "RUNNING")
_SILENCE_ALLOWED = 300  # seconds without an answer before wait() gives up
_SESSIONS_PER_RUN = re.compile(r"at most (\d+) sessions")


@dataclass(frozen=True)
class Check:
    """Whether a strategy can run. `problems` says what to change."""

    ok: bool
    problems: list[str]
    notes: list[str]

    def __bool__(self) -> bool:
        return self.ok


class Run:
    """A backtest that was started. Its result can be fetched for 24 hours."""

    def __init__(self, transport: Transport, run_id: str, request: dict[str, Any]):
        self._transport, self.id, self.request = transport, run_id, request

    def status(self) -> dict[str, Any]:
        """`state` is QUEUED, RUNNING, SUCCEEDED, FAILED or CANCELLED; `queue` says how long the wait is."""
        return self._transport.call("status", {"run_id": self.id})

    def cancel(self) -> None:
        self._transport.call("cancel", {"run_id": self.id})

    def wait(self, *, timeout: float = 1800, on_status: Callable[[dict[str, Any]], None] | None = None) -> Result:
        """Wait for the backtest and return its result."""
        deadline, pause, silent_since = time.monotonic() + timeout, 1.0, None
        while True:
            try:
                status = self.status()
                if status["state"] == "SUCCEEDED":
                    return Result(self._transport.call("result", {"run_id": self.id}), self.request, [self.id])
                silent_since = None
            except (ConnectionFailed, ServerBusy) as err:
                # The run goes on without us, so a dropped connection is waited out, not given up on.
                silent_since = silent_since or time.monotonic()
                if time.monotonic() - silent_since > _SILENCE_ALLOWED or time.monotonic() > deadline:
                    raise self._named(ConnectionFailed(f"{err.message} Run {self.id} may still finish: {self._pick_up}")) from err
            else:
                if status["state"] not in _UNFINISHED:
                    reason = status.get("failure_reason") or f"The backtest ended as {status['state'].lower()}."
                    raise self._named(RunFailed(reason))
                if on_status is not None:
                    on_status(status)
                if time.monotonic() > deadline:
                    raise self._named(RunFailed(f"Run {self.id} is still going after {timeout:.0f} seconds. {self._pick_up}"))
            time.sleep(pause)
            pause = min(pause * 1.3, 5.0)

    @property
    def _pick_up(self) -> str:
        return f'use client.get_run("{self.id}").wait() instead of starting it again.'

    def _named(self, error: BacktestError) -> BacktestError:
        error.run_id = self.id
        return error


class BacktestClient:
    """Connects with your token, from the `token` argument or the TAPETIDE_TOKEN variable."""

    def __init__(self, token: str | None = None, *, base_url: str = DEFAULT_URL, timeout: float = 90, telemetry: bool = True):
        secret = (token or os.environ.get("TAPETIDE_TOKEN") or "").strip()
        if not secret:
            raise AuthenticationError(f"No token. {TOKEN_HELP}")
        self._transport = Transport(secret, base_url, timeout)
        if not telemetry:
            _turn_off_reports()

    def check(self, strategy: Strategy, start: str, end: str) -> Check:
        """Check a strategy without running it."""
        request = strategy.to_request(start, end)
        check = self._check(request)
        telemetry.report("checked", ok=check.ok, refusal=_reason(check.problems, request), **describe(request))
        return check

    def submit(self, strategy: Strategy, start: str, end: str) -> Run:
        """Start a backtest and return at once."""
        return self._submit(strategy.to_request(start, end))

    def run(
        self,
        strategy: Strategy,
        start: str,
        end: str,
        *,
        split: bool = False,
        timeout: float = 1800,
        on_status: Callable[[dict[str, Any]], None] | None = None,
    ) -> Result:
        """Run a backtest and wait for the result.

        1-minute tests have a longest period per run. With `split=True` a longer one becomes
        several runs, joined into one result.
        """
        requests = self._parts(strategy, start, end) if split else [strategy.to_request(start, end)]
        results = self._run_all(requests, timeout, on_status, "split" if split else "run")
        return results[0] if len(results) == 1 else join(results, strategy.to_request(start, end))

    def sweep(
        self,
        strategy: Strategy,
        start: str,
        end: str,
        grid: dict[str, Sequence[Any]],
        *,
        max_runs: int = 10,
        timeout: float = 1800,
    ) -> Sweep:
        """Run every combination of some settings: `grid={"stop_loss_pct": [20, 30, 40]}`.

        Each combination is a backtest of its own. More than `max_runs` is refused before anything starts.
        """
        needed = math.prod(len(values) for values in grid.values())
        if needed > max_runs:
            raise InvalidStrategy(f"This sweep needs {needed} backtests. Make the grid smaller, or pass max_runs={needed}.")
        choices = combinations(grid)
        variants = [strategy.replace(**choice).to_request(start, end) for choice in choices]
        self._require_valid(variants, [str(choice) for choice in choices])
        telemetry.report("sweep", settings=sorted(grid), runs=len(choices))
        return Sweep(list(zip(choices, self._run_all(variants, timeout, None, "sweep"))))

    def get_run(self, run_id: str) -> Run:
        """Pick up a run started earlier, or somewhere else, by its id."""
        return Run(self._transport, run_id, {})

    def coverage(self, underlying: str, *, instrument: str | None = None) -> dict[str, Any]:
        """Which dates can be tested. Dates and counts only, no prices."""
        arguments = {"underlying": underlying.upper(), **({"instrument": instrument} if instrument else {})}
        return self._transport.call("data_coverage", arguments)

    def limits(self) -> dict[str, Any]:
        """How many runs you may have going at once, and how long results are kept."""
        return self._transport.call("plan", {})

    def request_feature(self, text: str) -> None:
        """Tell the Tapetide team what is missing. Sends this text and nothing else about you."""
        telemetry.report("feature_requested", text=text[:2000])

    def _check(self, request: dict[str, Any]) -> Check:
        answer = self._transport.call("validate", request)
        problems: list[str] = []
        notes: list[str] = []
        for item in answer.get("diagnostics") or []:
            (problems if item["severity"] == "error" else notes).append(item["message"])
        return Check(bool(answer["ok"]), problems, notes)

    def _submit(self, request: dict[str, Any]) -> Run:
        keyed = {**request, "idempotency_key": request.get("idempotency_key") or str(uuid.uuid4())}
        return Run(self._transport, self._transport.call("run", keyed)["run_id"], request)

    def _parts(self, strategy: Strategy, start: str, end: str) -> list[dict[str, Any]]:
        request = strategy.to_request(start, end)
        problems = self._check(request).problems
        limit = _SESSIONS_PER_RUN.search(problems[0]) if len(problems) == 1 else None
        if limit is None:
            return [request]  # short enough, or wrong in a way that splitting does not help
        periods = split_period(start, end, int(limit.group(1)))
        parts = [strategy.to_request(*period) for period in periods]
        self._require_valid(parts, [f"{first} to {last}" for first, last in periods])
        return parts

    def _require_valid(self, requests: list[dict[str, Any]], names: list[str]) -> None:
        """Every run is checked before the first one starts, so a mistake costs nothing."""
        for name, request in zip(names, requests):
            check = self._check(request)
            if not check.ok:
                raise InvalidStrategy(f"{name}: {check.problems[0]}", check.problems)

    def _run_all(self, requests: list[dict[str, Any]], timeout: float, on_status: Any, source: str) -> list[Result]:
        results: list[Result] = []
        for request in requests:
            try:
                results.append(self._measured(request, timeout, on_status, source))
            except BacktestError as err:
                err.finished = results
                raise
        return results

    def _measured(self, request: dict[str, Any], timeout: float, on_status: Any, source: str) -> Result:
        started, error = time.monotonic(), None
        try:
            return self._submit(request).wait(timeout=timeout, on_status=on_status)
        except BacktestError as err:
            error = err
            raise
        finally:
            telemetry.report(
                "run",
                ok=error is None,
                error=error.kind if error else None,
                refusal=_reason([error.message], request) if error else None,
                seconds=round(time.monotonic() - started),
                source=source,
                **describe(request),
            )


def _turn_off_reports() -> None:
    telemetry.set_enabled(False)


def _reason(problems: list[str], request: dict[str, Any]) -> str | None:
    return telemetry.scrub(problems[0], request) if problems else None
