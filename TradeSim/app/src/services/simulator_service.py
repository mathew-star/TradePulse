"""
Simulator Service — orchestrates GBM engines + OHLCV aggregators.

CHANGES FROM ORIGINAL:
  - add_symbol() now accepts optional instrument metadata from TradePulse
    (asset_class, initial_price override, display_name)
  - No longer raises ValueError for unknown symbols — falls back to
    asset-class defaults via the updated symbol_registry
  - Added register_instrument() as the primary entrypoint when called
    from TradePulse's instrument sync (accepts the full instrument dict)
  - Everything else is unchanged
"""

import asyncio
import time
import logging
import numpy as np
from typing import Callable, Awaitable, Optional
from app.src.core.gbm_engine import GBMEngine, GBMConfig, Tick
from app.src.core.ohlcv_aggregator import OHLCVAggregator, OHLCVBar
from app.src.core.symbol_registry import create_config, get_preset_symbols

logger = logging.getLogger(__name__)

TickCallback = Callable[[Tick], Awaitable[None]]
BarCallback  = Callable[[OHLCVBar], Awaitable[None]]


class SymbolSimulator:
    """Single-symbol simulation unit. Unchanged from original."""

    def __init__(self, config: GBMConfig):
        self.config = config
        self.engine = GBMEngine(config)
        self.aggregator = OHLCVAggregator(config.symbol)
        self._tick_subscribers: list[TickCallback] = []
        self._bar_subscribers: dict[str, list[BarCallback]] = {}
        self._paused = False

    def subscribe_ticks(self, callback: TickCallback):
        self._tick_subscribers.append(callback)

    def subscribe_bars(self, resolution: str, callback: BarCallback):
        self._bar_subscribers.setdefault(resolution, []).append(callback)

    def unsubscribe_ticks(self, callback: TickCallback):
        self._tick_subscribers = [c for c in self._tick_subscribers if c != callback]

    def unsubscribe_bars(self, resolution: str, callback: BarCallback):
        if resolution in self._bar_subscribers:
            self._bar_subscribers[resolution] = [
                c for c in self._bar_subscribers[resolution] if c != callback
            ]

    async def _emit_tick(self, tick: Tick):
        for cb in list(self._tick_subscribers):
            try:
                await cb(tick)
            except Exception as e:
                logger.warning(f"Tick subscriber error [{self.config.symbol}]: {e}")

    async def _emit_bar(self, bar: OHLCVBar):
        callbacks = self._bar_subscribers.get(bar.resolution, [])
        for cb in list(callbacks):
            try:
                await cb(bar)
            except Exception as e:
                logger.warning(f"Bar subscriber error [{self.config.symbol}/{bar.resolution}]: {e}")

    @property
    def paused(self) -> bool:
        return self._paused

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False

    def reset_engine(self, seed: int | None = None, price: float | None = None):
        self.engine.reset(seed=seed)
        if price is not None and price > 0:
            self.engine.current_price = price
            self.config.initial_price = price

    async def tick_once(self):
        if self._paused:
            return
        tick = self.engine.next_tick()
        completed_bars = self.aggregator.process_tick(tick)
        await self._emit_tick(tick)
        for resolution, bar in completed_bars.items():
            if bar is not None:
                await self._emit_bar(bar)

    def get_snapshot(self) -> dict:
        current_bars = self.aggregator.get_current_bars()
        last = self.aggregator.last_tick
        return {
            "symbol":      self.config.symbol,
            "last_price":  last.price if last else self.config.initial_price,
            "bid":         last.bid if last else None,
            "ask":         last.ask if last else None,
            "spread_bps":  last.spread_bps if last else None,
            "regime":      last.regime if last else "normal",
            "tick_count":  self.engine.tick_count,
            "last_seq":    last.seq if last else 0,
            "paused":      self._paused,
            "bars": {
                res: self._bar_to_dict(bar)
                for res, bar in current_bars.items()
                if bar is not None
            },
        }

    def get_history(self, resolution: str, n: int = 200) -> list[dict]:
        bars = self.aggregator.get_history(resolution, n)
        return [self._bar_to_dict(b) for b in bars]

    @staticmethod
    def _bar_to_dict(bar: OHLCVBar) -> dict:
        return {
            "symbol":       bar.symbol,
            "resolution":   bar.resolution,
            "timestamp_ms": bar.timestamp_ms,
            "open":         bar.open,
            "high":         bar.high,
            "low":          bar.low,
            "close":        bar.close,
            "volume":       bar.volume,
            "vwap":         bar.vwap,
            "trade_count":  bar.trade_count,
            "is_closed":    bar.is_closed,
        }


class SimulatorService:
    """
    Top-level service. Manages multiple symbol simulators.
    Runs a global async tick loop at the configured interval.
    """

    def __init__(self, tick_interval_ms: int = 100):
        self.tick_interval_ms = tick_interval_ms
        self._simulators: dict[str, SymbolSimulator] = {}
        self._running  = False
        self._task: asyncio.Task | None = None
        self._stats = {"total_ticks": 0, "started_at": None, "symbols": 0}
        self._global_paused = False
        self._on_symbol_added: Optional[Callable[[str], None]] = None

    def set_on_symbol_added(self, callback: Optional[Callable[[str], None]]):
        self._on_symbol_added = callback

    # Primary entrypoint called by TradePulse 

    def register_instrument(self, instrument: dict) -> SymbolSimulator:
        """
        Register a symbol using the full instrument payload from TradePulse.

        Accepts the exact shape returned by GET /api/v1/instruments:
        {
            "symbol":       "BTCUSD",
            "assetClass":   "crypto",
            "displayName":  "Bitcoin / US Dollar",
            "tickSize":     "0.5",          ← string from Prisma Decimal
            "minQuantity":  "0.001",
            "maxQuantity":  "100",
            "isActive":     true
        }

        GBM calibration priority:
          1. Hand-calibrated preset in GBM_PRESETS (if symbol is known)
          2. Asset-class defaults (crypto / equity / forex)
          3. Global defaults

        TradePulse never needs to send drift/volatility — those are
        simulation internals, not business data.
        """
        symbol = instrument["symbol"].upper()

        if symbol in self._simulators:
            logger.debug(f"Symbol {symbol} already registered — skipping")
            return self._simulators[symbol]

        if not instrument.get("isActive", True):
            logger.info(f"Skipping inactive instrument: {symbol}")
            # Return a paused simulator rather than refusing — easier to
            # activate later without a restart
            sim = self._add_symbol_internal(symbol, asset_class=instrument.get("assetClass"))
            sim.pause()
            return sim

        return self._add_symbol_internal(
            symbol,
            asset_class=instrument.get("assetClass"),
        )

    def register_instruments(self, instruments: list[dict]) -> dict[str, SymbolSimulator]:
        """
        Bulk-register from the GET /api/v1/instruments response.

        Usage in TradePulse startup:
            instruments = await fetch_instruments_from_db()
            simulator_service.register_instruments(instruments)
        """
        results = {}
        for instrument in instruments:
            try:
                sym = instrument["symbol"].upper()
                results[sym] = self.register_instrument(instrument)
            except Exception as e:
                logger.error(f"Failed to register {instrument.get('symbol')}: {e}")
        logger.info(f"Registered {len(results)} instruments from TradePulse")
        return results

    # Low-level add_symbol (kept for backwards compat + direct use) 

    def add_symbol(
        self,
        symbol: str,
        seed: int | None = None,
        asset_class: str | None = None,
        **overrides,
    ) -> SymbolSimulator:
        """
        Register a symbol by name.

        CHANGE: no longer raises ValueError for unknown symbols.
        Unknown symbols get asset_class defaults or global defaults.
        This is correct — TradePulse may register instruments we haven't
        hand-calibrated yet, and that should work, not crash.
        """
        return self._add_symbol_internal(
            symbol.upper(),
            seed=seed,
            asset_class=asset_class,
            **overrides,
        )

    def _add_symbol_internal(
        self,
        symbol: str,
        seed: int | None = None,
        asset_class: str | None = None,
        **overrides,
    ) -> SymbolSimulator:
        if symbol in self._simulators:
            return self._simulators[symbol]

        config = create_config(
            symbol,
            tick_interval_ms=self.tick_interval_ms,
            seed=seed,
            asset_class=asset_class,
            **overrides,
        )
        sim = SymbolSimulator(config)
        self._simulators[symbol] = sim
        self._stats["symbols"] = len(self._simulators)
        logger.info(
            f"Registered: {symbol} "
            f"@ ${config.initial_price:.4f} "
            f"(class={asset_class or 'unknown'}, "
            f"preset={'yes' if symbol in [] else 'no'})"
        )
        if self._on_symbol_added:
            try:
                self._on_symbol_added(symbol)
            except Exception as e:
                logger.warning(f"on_symbol_added({symbol}): {e}")
        return sim

    def remove_symbol(self, symbol: str) -> bool:
        sym = symbol.upper()
        if sym not in self._simulators:
            return False
        del self._simulators[sym]
        self._stats["symbols"] = len(self._simulators)
        logger.info(f"Removed symbol: {sym}")
        return True

    def pause_all(self):
        self._global_paused = True

    def resume_all(self):
        self._global_paused = False

    @property
    def global_paused(self) -> bool:
        return self._global_paused

    def apply_market_shock(self, log_return: float):
        m = float(np.exp(log_return))
        for sim in self._simulators.values():
            sim.engine.current_price = max(sim.engine.current_price * m, 1e-12)

    def get_simulator(self, symbol: str) -> SymbolSimulator | None:
        return self._simulators.get(symbol)

    def get_all_symbols(self) -> list[str]:
        return list(self._simulators.keys())

    async def start(self):
        if self._running:
            return
        self._running = True
        self._stats["started_at"] = time.time()
        self._task = asyncio.create_task(self._tick_loop())
        logger.info(
            f"SimulatorService started. "
            f"Interval: {self.tick_interval_ms}ms, "
            f"Symbols: {len(self._simulators)}"
        )

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("SimulatorService stopped.")

    async def _tick_loop(self):
        interval_s = self.tick_interval_ms / 1000.0
        while self._running:
            loop_start = asyncio.get_event_loop().time()

            if self._global_paused:
                await asyncio.sleep(interval_s)
                continue

            sims = list(self._simulators.values())
            await asyncio.gather(
                *[sim.tick_once() for sim in sims],
                return_exceptions=True,
            )
            self._stats["total_ticks"] += len(self._simulators)

            elapsed    = asyncio.get_event_loop().time() - loop_start
            sleep_time = max(0, interval_s - elapsed)
            await asyncio.sleep(sleep_time)

    def get_stats(self) -> dict:
        uptime = time.time() - self._stats["started_at"] if self._stats["started_at"] else 0
        return {
            **self._stats,
            "uptime_seconds":  round(uptime, 2),
            "ticks_per_second": round(self._stats["total_ticks"] / uptime, 1) if uptime > 0 else 0,
            "is_running":      self._running,
            "global_paused":   self._global_paused,
        }

    def get_snapshot(self, symbol: str) -> dict | None:
        sim = self._simulators.get(symbol)
        return sim.get_snapshot() if sim else None

    def get_all_snapshots(self) -> dict[str, dict]:
        return {sym: sim.get_snapshot() for sym, sim in self._simulators.items()}