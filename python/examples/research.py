"""Test an idea, look at when it loses, and compare a few stops. Uses four backtests."""

from tapetide_backtesting_sdk import BacktestClient, intraday, level, sell

START, END = "2026-09-01", "2026-10-30"

client = BacktestClient()
strangle = intraday(
    "NIFTY",
    [sell.call("1%"), sell.put("1%")],
    entry="09:20",
    exit="15:15",
    stop_loss_pct=30,
    only_when=level.vix_prev_close > 11,
)

check = client.check(strangle, START, END)
if not check:
    raise SystemExit("\n".join(check.problems))

result = client.run(strangle, START, END)
print(result)
for reason, trades in result.trades.group_by("exit_reason").items():
    print(f"  {reason:12} {len(trades):4} trades  Rs {trades.stats.net_pnl:>12,.2f}")
print(f"  With Rs 0.50 more slippage a unit: Rs {result.trades.adjust(lambda t: -0.5 * t.quantity).stats.net_pnl:,.2f}")

sweep = client.sweep(strangle, START, END, {"stop_loss_pct": [20, 40, 60]})
for settings, version in sweep.ranked():
    print(f"  stop {settings['stop_loss_pct']}%: Rs {version.net_pnl:,.2f}")
print(sweep.warning or "")
print("\n".join(f"- {line}" for line in result.caveats))
