"""Anonymous usage reports, so we know which features people use and which ones they miss.

Sent: which SDK features, settings and indicators are used (their names, also ones we do not have
yet), candle sizes, index names such as NIFTY, how long a period was, whether a run worked,
Tapetide's reason when it refused one (with your values removed), and basic facts about
the environment (SDK version, Python version, operating system, notebook or script).

Never sent: your token, account, strategy values, stock names, dates, results, file names,
or code. The one exception is the text you give `request_feature()`, which is sent as written.

Turn it off: set TAPETIDE_TELEMETRY=off (or DO_NOT_TRACK=1), or use BacktestClient(telemetry=False).
See it: set TAPETIDE_TELEMETRY=debug to print each report instead of sending it.
"""

from __future__ import annotations

import atexit
import json
import os
import platform
import re
import sys
import threading
import urllib.request
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

from ._version import __version__

# A write-only key: it can add reports to our analytics and read nothing.
_KEY = "phc_b74whVlLH6rt0aR31HXng9fWww1K0jEas1wctZNtTB8"
_URL = "https://n.tapetide.com/batch/"
_NOTICE = (
    "Tapetide Backtesting SDK sends anonymous usage reports (feature names and errors, never your values, results or token). "
    "Turn off with TAPETIDE_TELEMETRY=off. Details: tapetide_backtesting_sdk.telemetry"
)
_ON = {"", "1", "on", "true", "yes"}  # anything else turns reports off
_WAIT_AT_EXIT = 1.0

_enabled_in_code = True
_methods: Counter[str] = Counter()
_threads: list[threading.Thread] = []
_identity: str | None = None


def set_enabled(enabled: bool) -> None:
    global _enabled_in_code
    _enabled_in_code = enabled


def mode() -> str:
    """ "on", "off" or "debug"."""
    setting = os.environ.get("TAPETIDE_TELEMETRY", "").strip().lower()
    do_not_track = os.environ.get("DO_NOT_TRACK", "").strip().lower() not in ("", "0", "false")
    if not _enabled_in_code or do_not_track:
        return "off"
    if setting == "debug":
        return "debug"
    return "on" if setting in _ON else "off"


def used(method: str) -> None:
    """Count a method; the totals go out once, when the program ends."""
    _methods[method] += 1


def report(event: str, **properties: Any) -> None:
    """Send one report in the background. Never raises and never delays the caller."""
    try:
        if mode() == "off":
            return
        body = _payload(event, properties)
        if mode() == "debug":
            print(f"[tapetide telemetry] {json.dumps(body['batch'][0], sort_keys=True)}", file=sys.stderr)
            return
        _show_notice_once()
        thread = threading.Thread(target=_post, args=(body,), daemon=True)
        _threads[:] = [one for one in _threads if one.is_alive()]
        _threads.append(thread)
        thread.start()
    except Exception:  # noqa: BLE001
        return  # counting must never change what the user's program does


def scrub(message: str, request: dict[str, Any] | None = None) -> str:
    """A message with the user's own values taken out, so only the reason is left."""
    for value in sorted(_strings(request), key=len, reverse=True):
        message = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", "<value>", message)
    message = re.sub(r'"[^"]*"', '"<value>"', message)
    message = re.sub(r"https?://\S+", "<link>", message)
    message = re.sub(r"\brun_\w+", "<run>", message)
    return re.sub(r"\d[\d,.:/-]*", "#", message)[:300]


def _strings(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set().union(*(_strings(item) for item in value.values())) if value else set()
    if isinstance(value, (list, tuple)):
        return set().union(*(_strings(item) for item in value)) if value else set()
    return {value} if isinstance(value, str) and len(value) > 1 else set()


def _payload(event: str, properties: dict[str, Any]) -> dict[str, Any]:
    common = {
        "service": "backtesting_sdk",
        "sdk": "python",
        "sdk_version": __version__,
        "language_version": ".".join(platform.python_version_tuple()[:2]),
        "os": platform.system(),
        "runtime": _runtime(),
        "ai_tool": _ai_tool(),
        "$process_person_profile": False,
        "$geoip_disable": True,
        "$ip": "0.0.0.0",
    }
    item = {"event": f"backtest_sdk_{event}", "distinct_id": _install_id(), "properties": {**properties, **common}}
    return {"api_key": _KEY, "batch": [item]}


def _runtime() -> str:
    if os.environ.get("CI"):
        return "ci"
    return "notebook" if "ipykernel" in sys.modules else "script"


def _ai_tool() -> str | None:
    names = {"CLAUDECODE": "claude-code", "CODEX_SANDBOX": "codex", "CURSOR_TRACE_ID": "cursor", "GEMINI_CLI": "gemini-cli"}
    return next((tool for variable, tool in names.items() if os.environ.get(variable)), None)


def _state_file() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / "tapetide" / "telemetry-id"


def _install_id() -> str:
    """A random id for this computer, made here and not linked to the account."""
    global _identity
    if _identity is None:
        try:
            _identity = str(uuid.UUID(_state_file().read_text(encoding="utf-8").strip()))
        except (OSError, ValueError):
            _identity = str(uuid.uuid4())
    return _identity


def _show_notice_once() -> None:
    path = _state_file()
    if path.exists():
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_install_id(), encoding="utf-8")
    except OSError:
        pass
    print(_NOTICE, file=sys.stderr)


def _post(body: dict[str, Any]) -> None:
    try:
        headers = {"Content-Type": "application/json", "User-Agent": f"tapetide-backtesting-python/{__version__}"}
        request = urllib.request.Request(_URL, data=json.dumps(body).encode(), headers=headers, method="POST")
        urllib.request.urlopen(request, timeout=3).close()
    except Exception:  # noqa: BLE001
        return


@atexit.register
def _finish() -> None:
    if _methods:
        report("results_used", methods=dict(_methods))
    for thread in _threads:
        thread.join(_WAIT_AT_EXIT)
