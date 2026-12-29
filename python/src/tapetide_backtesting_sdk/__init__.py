"""Backtest Indian options, futures and stocks in a few lines. Lot sizes, expiries and fees are included."""

from ._version import __version__
from .analysis import Stats, Trades
from .client import BacktestClient, Check, Run
from .errors import (
    AuthenticationError,
    BacktestError,
    ConnectionFailed,
    DailyLimitReached,
    InvalidStrategy,
    PlanRequired,
    RunFailed,
    RunNotFound,
    ServerBusy,
)
from .expressions import Condition, Operand, pct_diff
from .indicators import (
    adx,
    atr,
    bollinger,
    captured,
    donchian,
    ema,
    indicator,
    level,
    macd,
    pattern,
    price,
    rsi,
    signal_bar,
    sma,
    supertrend,
    volume,
    volume_sma,
    vwap,
)
from .legs import buy, sell, strike
from .result import Result
from .strategy import Strategy, basket, intraday, positional, side, stock
from .sweep import Sweep
from .trades import Trade

__all__ = [
    "AuthenticationError",
    "BacktestClient",
    "BacktestError",
    "Check",
    "Condition",
    "ConnectionFailed",
    "DailyLimitReached",
    "InvalidStrategy",
    "Operand",
    "PlanRequired",
    "Result",
    "Run",
    "RunFailed",
    "RunNotFound",
    "ServerBusy",
    "Stats",
    "Strategy",
    "Sweep",
    "Trade",
    "Trades",
    "__version__",
    "adx",
    "atr",
    "basket",
    "bollinger",
    "buy",
    "captured",
    "donchian",
    "ema",
    "indicator",
    "intraday",
    "level",
    "macd",
    "pattern",
    "pct_diff",
    "positional",
    "price",
    "rsi",
    "sell",
    "side",
    "signal_bar",
    "sma",
    "stock",
    "strike",
    "supertrend",
    "volume",
    "volume_sma",
    "vwap",
]  # fmt: skip
