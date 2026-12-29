import os

import pytest
from server import FakeServer, ok, result

from tapetide_backtesting_sdk import BacktestClient, telemetry

# Off for the whole test process: the SDK also reports when Python exits, after fixtures are undone.
os.environ["TAPETIDE_TELEMETRY"] = "off"


@pytest.fixture(autouse=True)
def no_real_reports(monkeypatch, tmp_path):
    """No test may send a usage report or touch the user's settings folder."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("DO_NOT_TRACK", raising=False)
    monkeypatch.setattr(telemetry, "_enabled_in_code", True)
    monkeypatch.setattr(telemetry, "_identity", None)
    monkeypatch.setattr("time.sleep", lambda _: None)


@pytest.fixture
def server():
    fake = FakeServer()
    fake.answer("validate", ok({"ok": True, "diagnostics": None}))
    fake.answer("run", ok({"run_id": "run_1", "state": "QUEUED"}))
    fake.answer("status", ok({"run_id": "run_1", "state": "RUNNING"}), ok({"run_id": "run_1", "state": "SUCCEEDED"}))
    fake.answer("result", ok(result([1000, -500, 300])))
    yield fake
    fake.close()


@pytest.fixture
def client(server):
    return BacktestClient("secret-token", base_url=server.url)
