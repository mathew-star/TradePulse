"""
OHLCV Aggregator — converts raw tick stream into candlestick bars.

Tick → 100ms bars → 1s bars → 1m bars → 1h bars

This is a multi-resolution time-series pipeline.
Each resolution is a separate aggregation window.

At the starting i created the aggregation service in the fastapi itself, because at the starting Tradesim was not just a simulator
it was a simulator and a service. 
Now i moved the aggregator to the Trade Pulse project .

NOTE!-- This aggregator is now the old on , the new aggregator service in trade Pulse will be used.
"""

from dataclasses import dataclass, field
from typing import Optional
from collections import defaultdict
import time
from .gbm_engine import Tick


@dataclass
class OHLCVBar:
    symbol: str
    resolution: str       # "1s", "1m", "1h"
    timestamp_ms: int     # Bar open time
    open: float
    high: float
    low: float
    close: float
    volume: float
    trade_count: int
    vwap: float           # Volume-weighted average price
    is_closed: bool = False   # True when bar period is complete


class ResolutionAggregator:
    """Aggregates ticks into bars for a single resolution."""

    RESOLUTION_MS = {
        "1s": 1_000,
        "1m": 60_000,
        "1h": 3_600_000,
        "1d": 86_400_000,
    }

    def __init__(self, symbol: str, resolution: str):
        self.symbol = symbol
        self.resolution = resolution
        self.bar_ms = self.RESOLUTION_MS[resolution]
        self._current_bar: Optional[OHLCVBar] = None
        self._vwap_numerator = 0.0   # sum(price * volume)
        self._completed_bars: list[OHLCVBar] = []

    def _bar_start(self, timestamp_ms: int) -> int:
        """Floor timestamp to the start of the current bar period."""
        return (timestamp_ms // self.bar_ms) * self.bar_ms

    def process_tick(self, tick: Tick) -> Optional[OHLCVBar]:
        """
        Process one tick. Returns a completed bar if the period just closed,
        otherwise returns None.
        """
        bar_start = self._bar_start(tick.timestamp_ms)
        completed_bar = None

        if self._current_bar is None:
            # First tick ever
            self._open_new_bar(tick, bar_start)

        elif bar_start > self._current_bar.timestamp_ms:
            # New period — close current bar and open a new one
            self._current_bar.is_closed = True
            completed_bar = self._current_bar
            self._completed_bars.append(completed_bar)
            self._open_new_bar(tick, bar_start)

        else:
            # Same period — update running bar
            self._update_bar(tick)

        return completed_bar

    def _open_new_bar(self, tick: Tick, bar_start: int):
        self._current_bar = OHLCVBar(
            symbol=self.symbol,
            resolution=self.resolution,
            timestamp_ms=bar_start,
            open=tick.price,
            high=tick.price,
            low=tick.price,
            close=tick.price,
            volume=tick.volume,
            trade_count=1,
            vwap=tick.price,
        )
        self._vwap_numerator = tick.price * tick.volume

    def _update_bar(self, tick: Tick):
        bar = self._current_bar
        bar.high = max(bar.high, tick.price)
        bar.low = min(bar.low, tick.price)
        bar.close = tick.price
        bar.volume += tick.volume
        bar.trade_count += 1
        self._vwap_numerator += tick.price * tick.volume
        bar.vwap = self._vwap_numerator / bar.volume if bar.volume > 0 else tick.price

    @property
    def current_bar(self) -> Optional[OHLCVBar]:
        """The live, still-forming bar (not yet closed)."""
        return self._current_bar

    def get_history(self, n: int) -> list[OHLCVBar]:
        """Return last N completed bars."""
        return self._completed_bars[-n:]


class OHLCVAggregator:
    """
    Multi-resolution OHLCV aggregator for a single symbol.
    Maintains separate aggregators for each time resolution.
    """

    DEFAULT_RESOLUTIONS = ["1s", "1m", "1h", "1d"]

    def __init__(self, symbol: str, resolutions: Optional[list[str]] = None):
        self.symbol = symbol
        self.resolutions = resolutions or self.DEFAULT_RESOLUTIONS
        self._aggregators = {
            res: ResolutionAggregator(symbol, res)
            for res in self.resolutions
        }
        self._tick_count = 0
        self._last_tick: Optional[Tick] = None

    def process_tick(self, tick: Tick) -> dict[str, Optional[OHLCVBar]]:
        """
        Feed a tick into all resolution aggregators.
        Returns dict of {resolution: completed_bar | None}
        """
        self._tick_count += 1
        self._last_tick = tick
        return {
            res: agg.process_tick(tick)
            for res, agg in self._aggregators.items()
        }

    def get_current_bars(self) -> dict[str, Optional[OHLCVBar]]:
        """Get the live (unclosed) bar for each resolution."""
        return {res: agg.current_bar for res, agg in self._aggregators.items()}

    def get_history(self, resolution: str, n: int = 100) -> list[OHLCVBar]:
        if resolution not in self._aggregators:
            raise ValueError(f"Unknown resolution: {resolution}. Available: {self.resolutions}")
        return self._aggregators[resolution].get_history(n)

    @property
    def last_tick(self) -> Optional[Tick]:
        return self._last_tick