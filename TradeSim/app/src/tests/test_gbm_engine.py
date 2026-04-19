"""
Unit tests for GBM Engine.
Run: pytest tests/ -v
"""
import pytest
import numpy as np
from src.core.gbm_engine import GBMEngine, GBMConfig


def make_engine(seed=42, symbol="AAPL", price=100.0, vol=0.20) -> GBMEngine:
    config = GBMConfig(
        symbol=symbol, initial_price=price,
        annual_drift=0.10, annual_volatility=vol,
        tick_interval_ms=100, seed=seed,
        enable_regimes=False, enable_jumps=False,
    )
    return GBMEngine(config)


class TestGBMDeterminism:
    def test_same_seed_same_prices(self):
        """Critical: same seed must produce identical prices every time."""
        e1, e2 = make_engine(42), make_engine(42)
        prices1 = [e1.next_tick().price for _ in range(100)]
        prices2 = [e2.next_tick().price for _ in range(100)]
        assert prices1 == prices2, "GBM must be deterministic with same seed"

    def test_different_seed_different_prices(self):
        e1, e2 = make_engine(1), make_engine(2)
        prices1 = [e1.next_tick().price for _ in range(50)]
        prices2 = [e2.next_tick().price for _ in range(50)]
        assert prices1 != prices2

    def test_reset_reproduces_sequence(self):
        engine = make_engine(99)
        prices_first = [engine.next_tick().price for _ in range(50)]
        engine.reset(seed=99)
        prices_second = [engine.next_tick().price for _ in range(50)]
        assert prices_first == prices_second


class TestGBMProperties:
    def test_prices_always_positive(self):
        """GBM guarantees positive prices — this must never fail."""
        engine = make_engine(vol=2.0)  # Extreme volatility
        for _ in range(10_000):
            tick = engine.next_tick()
            assert tick.price > 0, f"Price went negative: {tick.price}"

    def test_bid_less_than_ask(self):
        engine = make_engine()
        for _ in range(1000):
            tick = engine.next_tick()
            assert tick.bid < tick.ask, "Bid must be less than ask"
            assert tick.bid < tick.price < tick.ask, "Price must be between bid/ask"

    def test_drift_direction(self):
        """With high positive drift, price should trend up when each tick ~ 1 trading day."""
        # 100ms ticks make dt tiny; use ~1 day per tick so annual drift compounds meaningfully.
        day_ms = 86_400_000
        config = GBMConfig(
            symbol="TEST",
            initial_price=100.0,
            annual_drift=0.5,
            annual_volatility=0.01,
            tick_interval_ms=day_ms,
            seed=42,
            enable_regimes=False,
            enable_jumps=False,
        )
        engine = GBMEngine(config)
        prices = [engine.next_tick().price for _ in range(120)]
        assert prices[-1] > prices[0] * 1.2, "High drift should produce clear upward trend"

    def test_tick_count_increments(self):
        engine = make_engine()
        assert engine.tick_count == 0
        for i in range(10):
            engine.next_tick()
        assert engine.tick_count == 10

    def test_volume_positive(self):
        engine = make_engine()
        for _ in range(100):
            tick = engine.next_tick()
            assert tick.volume > 0


class TestOHLCVAggregator:
    def test_bar_ohlcv_integrity(self):
        """High must be >= Open, Close, Low. Low must be <= Open, Close, High."""
        from src.core.ohlcv_aggregator import OHLCVAggregator
        engine = make_engine()
        aggregator = OHLCVAggregator("AAPL")

        # Monotonic timestamps so 1s bars actually close (same wall clock = one giant bar)
        base_ts = 1_700_000_000_000
        for i in range(5000):
            tick = engine.next_tick(timestamp_ms=base_ts + i * 50)
            aggregator.process_tick(tick)

        bars = aggregator.get_history("1s", 50)
        assert len(bars) > 0, "Should have produced 1s bars"

        for bar in bars:
            assert bar.high >= bar.open, f"High {bar.high} < Open {bar.open}"
            assert bar.high >= bar.close, f"High {bar.high} < Close {bar.close}"
            assert bar.low <= bar.open, f"Low {bar.low} > Open {bar.open}"
            assert bar.low <= bar.close, f"Low {bar.low} > Close {bar.close}"
            assert bar.high >= bar.low
            assert bar.volume > 0
            assert bar.vwap >= bar.low
            assert bar.vwap <= bar.high


class TestHistoricalGeneration:
    def test_historical_length(self):
        engine = make_engine()
        ticks = engine.generate_historical(500)
        assert len(ticks) == 500

    def test_historical_timestamps_monotonic(self):
        engine = make_engine()
        ticks = engine.generate_historical(100)
        timestamps = [t.timestamp_ms for t in ticks]
        assert timestamps == sorted(timestamps), "Historical ticks must be monotonically ordered"