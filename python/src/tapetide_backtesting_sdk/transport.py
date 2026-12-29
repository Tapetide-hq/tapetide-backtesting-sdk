"""The one place that talks to Tapetide. Standard library only."""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

from ._version import __version__
from .errors import AuthenticationError, ConnectionFailed, ServerBusy, from_message

DEFAULT_URL = "https://backtest-mcp.tapetide.com"
TOKEN_HELP = "Create a token at https://tapetide.com/settings/tokens and set it as TAPETIDE_TOKEN."
_ATTEMPTS = 4


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The token must never follow a redirect to another host."""

    def redirect_request(self, *_: Any) -> None:
        return None


_opener = urllib.request.build_opener(_NoRedirect)


class Transport:
    def __init__(self, token: str, url: str, timeout: float):
        parts = urlparse(url)
        if parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("base_url must start with https://, because your token is sent to it")
        self._token = token
        self._endpoint = url.rstrip("/") + "/mcp"
        self._timeout = timeout

    def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Make one call. Safe to repeat: a run carries its own key, so a retry never starts a second one."""
        delay = 1.0
        for attempt in range(1, _ATTEMPTS + 1):
            try:
                return self._once(tool, arguments)
            except (ConnectionFailed, ServerBusy):
                if attempt == _ATTEMPTS:
                    raise
                time.sleep(delay)
                delay *= 3
        raise AssertionError("unreachable")

    def _once(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": f"backtest.{tool}", "arguments": arguments},
        }
        request = urllib.request.Request(
            self._endpoint,
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": f"tapetide-backtesting-python/{__version__}",
            },
        )
        try:
            with _opener.open(request, timeout=self._timeout) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as err:
            status, raw = err.code, err.read()
        except (OSError, http.client.HTTPException) as err:
            raise ConnectionFailed("Could not reach Tapetide. Check your internet connection and try again.") from err
        return _unpack(status, raw)


def _unpack(status: int, raw: bytes) -> dict[str, Any]:
    if status == 401:
        raise AuthenticationError(f"Tapetide did not accept this token. {TOKEN_HELP}")
    if status == 429:
        raise ServerBusy("Too many requests. Wait a minute, then try again.")
    try:
        reply = json.loads(raw)
    except ValueError:
        reply = None
    if not isinstance(reply, dict):
        raise ConnectionFailed(f"Tapetide returned an unexpected answer (HTTP {status}). Try again in a moment.")
    if "error" in reply:
        error = reply["error"] if isinstance(reply["error"], dict) else {"message": reply["error"]}
        message = str(error.get("message", "unknown error"))
        raise ConnectionFailed(message) if status >= 500 or error.get("code") == -32000 else from_message(message)
    result = reply.get("result") or {}
    if result.get("isError"):
        raise from_message(_text(result))
    if "structuredContent" not in result:
        raise ConnectionFailed("Tapetide returned an answer this version of the SDK cannot read. Try updating it.")
    return result["structuredContent"]


def _text(result: dict[str, Any]) -> str:
    content = result.get("content") or [{}]
    return str(content[0].get("text", "unknown error"))
