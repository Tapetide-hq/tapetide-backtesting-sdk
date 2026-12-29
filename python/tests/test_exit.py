import os
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).parents[1] / "src"
SCRIPT = """
import tapetide_backtesting_sdk.telemetry as t
t._post = lambda body: print(body["batch"][0]["event"])
t.used("trades")
"""


def reports_at_exit(setting, home):
    env = {**os.environ, "PYTHONPATH": str(SOURCE), "TAPETIDE_TELEMETRY": setting, "XDG_CONFIG_HOME": str(home)}
    return subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, check=True).stdout.strip()


def test_methods_are_reported_once_when_the_program_ends(tmp_path):
    assert reports_at_exit("on", tmp_path) == "backtest_sdk_results_used"
    assert reports_at_exit("off", tmp_path) == ""
