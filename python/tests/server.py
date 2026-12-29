"""A stand-in for Tapetide's server on this computer."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class FakeServer:
    def __init__(self):
        self.calls, self.headers, self.answers = [], [], {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                tool = body["params"]["name"].removeprefix("backtest.")
                outer.calls.append((tool, body["params"]["arguments"]))
                outer.headers.append(dict(self.headers))
                queue = outer.answers[tool]
                status, reply = queue.pop(0) if len(queue) > 1 else queue[0]
                self.send_response(status)
                if status in (301, 302, 307):
                    self.send_header("Location", "https://example.com/")
                self.end_headers()
                self.wfile.write(reply if isinstance(reply, bytes) else json.dumps(reply).encode())

            def log_message(self, *_):
                pass

        self._http = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._http.server_port}"
        threading.Thread(target=self._http.serve_forever, args=(0.005,), daemon=True).start()

    def answer(self, tool, *replies):
        self.answers[tool] = list(replies)

    def close(self):
        self._http.shutdown()
        self._http.server_close()


def ok(content):
    return 200, {"jsonrpc": "2.0", "id": 1, "result": {"content": [], "structuredContent": content, "isError": False}}


def refused(text):
    return 200, {"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": text}], "isError": True}}


def result(pnls, *, start_day=5, opening=100_000_00):
    """A finished run: one short call a day, with this P&L in rupees before a Rs 40 fee."""
    rows = [{"seq": 1, "date": "2026-10-05", "kind": "deposit", "lots": 0, "qty": 0, "price": "0.00", "cash": "100000.00"}]
    sessions, equity = [], opening
    for index, pnl in enumerate(pnls):
        date = f"2026-10-{start_day + index:02d}"
        contract = "NIFTY|2026-10-13|22600.00|CE"
        market = {"volume": 1, "open_interest": 2, "iv": 0.1, "forward": 22600.5}
        exit_price = 100 - pnl / 65
        rows += [
            {"kind": "open", "date": date, "at": "09:20", "contract": contract, "qty": -65, "price": "100.00", "cash": "6500.00", **market},
            {"kind": "fee", "date": date, "qty": 0, "price": "0.00", "cash": "-20.00"},
            {"kind": "close", "date": date, "at": "15:15", "contract": contract, "qty": 65, "price": f"{exit_price:.2f}",
             "cash": f"{pnl - 6500:.2f}", "reason": "clock_exit", "max_favourable_paise": 100, "max_adverse_paise": -200, **market},
            {"kind": "fee", "date": date, "qty": 0, "price": "0.00", "cash": "-20.00"},
        ]  # fmt: skip
        equity += round((pnl - 40) * 100)
        sessions.append({"date": date, "equity_paise": equity})
    net = equity - opening
    return {
        "underlying": "NIFTY",
        "opening_capital": {"paise": opening},
        "disclosure": "Modelled.",
        "coverage": {"derived_lot_symbols": ["note"]},
        "costs": {"fees_paise": 4000 * len(pnls), "slippage_paise": 0},
        "trade_stats": {
            "round_trips": {"count": len(pnls)},
            "open_at_window_end": {"round_trips": 0},
            "reconciliation": {"net_pnl_paise": net},
        },
        "sessions": sessions,
        "trades": rows,
    }
