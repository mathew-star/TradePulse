"""
GBM Engine — Geometric Brownian Motion price simulator.

The math:
    dS = μS dt + σS dW
    S(t) = S(0) * exp((μ - σ²/2)t + σ√t * Z)

Where:
    S   = asset price
    μ   = drift (annualized expected return)
    σ   = volatility (annualized standard deviation)
    dW  = Wiener process increment (standard normal * sqrt(dt))
    Z   ~ N(0, 1)

Why GBM?
- Prices are always positive (log-normal distribution)
- Returns are normally distributed (reasonable approximation)
- Used by Black-Scholes, standard in quant finance
"""

import numpy as np
from dataclasses import dataclass
from typing import Optional
import time


@dataclass
class GBMConfig:
    symbol: str
    initial_price: float
    annual_drift: float
    annual_volatility: float
    tick_interval_ms: int = 100
    seed: Optional[int] = None
    enable_regimes: bool = True
    calm_volatility_multiplier: float = 0.5
    crisis_volatility_multiplier: float = 3.0
    regime_switch_probability: float = 0.001
    enable_jumps: bool = True
    jump_probability: float = 0.0005
    jump_mean: float = 0.0
    jump_std: float = 0.02
    # L2-style depth (for execution / risk simulators downstream)
    enable_order_book_depth: bool = True
    order_book_levels: int = 5


@dataclass
class Tick:
    symbol: str
    price: float
    timestamp_ms: int
    volume: float
    bid: float
    ask: float
    spread_bps: float
    regime: str
    is_jump: bool
    seq: int = 0  # monotonic per symbol — gap detection on consumers
    bid_levels: Optional[list] = None  # [{"price", "size"}, ...] best first
    ask_levels: Optional[list] = None


class GBMEngine:
    TRADING_DAYS_PER_YEAR = 252
    SECONDS_PER_DAY = 86_400
    MS_PER_SECOND = 1_000

    def __init__(self, config: GBMConfig):
        self.config = config
        self.rng = np.random.default_rng(config.seed)
        self.current_price = config.initial_price
        self.current_regime = "normal"
        self._tick_count = 0
        self._seq = 0

        ticks_per_year = (
            self.TRADING_DAYS_PER_YEAR
            * self.SECONDS_PER_DAY
            * self.MS_PER_SECOND
            / config.tick_interval_ms
        )
        self.dt = 1.0 / ticks_per_year
        self._base_drift = config.annual_drift
        self._base_vol = config.annual_volatility
        self._base_spread_bps = self._compute_base_spread()

    def _compute_base_spread(self) -> float:
        daily_vol = self._base_vol / np.sqrt(self.TRADING_DAYS_PER_YEAR)
        return max(1.0, daily_vol * 100 * 0.1)

    def _get_regime_vol_multiplier(self) -> float:
        cfg = self.config
        if not cfg.enable_regimes:
            return 1.0
        transition = self.rng.random()
        if self.current_regime == "normal":
            if transition < cfg.regime_switch_probability:
                self.current_regime = self.rng.choice(["calm", "crisis"], p=[0.7, 0.3])
        elif self.current_regime == "calm":
            if transition < cfg.regime_switch_probability * 2:
                self.current_regime = "normal"
        elif self.current_regime == "crisis":
            if transition < cfg.regime_switch_probability * 0.5:
                self.current_regime = "normal"
        return {"normal": 1.0, "calm": cfg.calm_volatility_multiplier, "crisis": cfg.crisis_volatility_multiplier}[self.current_regime]

    def _generate_jump(self) -> float:
        if not self.config.enable_jumps:
            return 0.0
        if self.rng.random() < self.config.jump_probability:
            return float(self.rng.normal(self.config.jump_mean, self.config.jump_std))
        return 0.0

    def _compute_volume(self, vol_multiplier: float, is_jump: bool) -> float:
        base_volume = self.current_price * 100
        regime_factor = vol_multiplier * (3.0 if is_jump else 1.0)
        return float(self.rng.lognormal(mean=np.log(base_volume * regime_factor + 1), sigma=0.5))

    @property
    def tick_count(self) -> int:
        return self._tick_count

    @property
    def seq(self) -> int:
        return self._seq

    def _depth_ladder(
        self, mid: float, best_bid: float, best_ask: float, spread_bps: float, n: int
    ) -> tuple[Optional[list], Optional[list]]:
        if not self.config.enable_order_book_depth or n <= 0:
            return None, None
        half_spread_px = max((best_ask - best_bid) / 2, mid * 1e-8)
        step = max(half_spread_px * 0.8, mid * (spread_bps / 10_000) * 0.15)
        bids, asks = [], []
        base_sz = self.current_price * 10
        for i in range(n):
            bpx = round(max(best_bid - i * step, mid * 1e-6), 6)
            apx = round(best_ask + i * step, 6)
            sz_b = float(self.rng.lognormal(mean=np.log(base_sz / (i + 1) + 1), sigma=0.35))
            sz_a = float(self.rng.lognormal(mean=np.log(base_sz / (i + 1) + 1), sigma=0.35))
            bids.append({"price": bpx, "size": round(sz_b, 4)})
            asks.append({"price": apx, "size": round(sz_a, 4)})
        return bids, asks

    def next_tick(self, timestamp_ms: Optional[int] = None) -> Tick:
        vol_multiplier = self._get_regime_vol_multiplier()
        effective_vol = self._base_vol * vol_multiplier
        Z = self.rng.standard_normal()
        drift_term = (self._base_drift - 0.5 * effective_vol ** 2) * self.dt
        diffusion_term = effective_vol * np.sqrt(self.dt) * Z
        jump_return = self._generate_jump()
        is_jump = jump_return != 0.0
        self.current_price = self.current_price * np.exp(drift_term + diffusion_term + jump_return)
        spread_bps = self._base_spread_bps * vol_multiplier * (2.0 if is_jump else 1.0)
        half_spread = self.current_price * (spread_bps / 10_000) / 2
        ts = timestamp_ms or int(time.time() * 1000)
        self._tick_count += 1
        self._seq += 1
        bid_px = round(self.current_price - half_spread, 4)
        ask_px = round(self.current_price + half_spread, 4)
        n_lv = max(1, min(int(self.config.order_book_levels), 20))
        bl, al = self._depth_ladder(
            self.current_price, bid_px, ask_px, spread_bps, n_lv
        )
        return Tick(
            symbol=self.config.symbol,
            price=round(self.current_price, 4),
            timestamp_ms=ts,
            volume=round(self._compute_volume(vol_multiplier, is_jump), 2),
            bid=bid_px,
            ask=ask_px,
            spread_bps=round(spread_bps, 3),
            regime=self.current_regime,
            is_jump=is_jump,
            seq=self._seq,
            bid_levels=bl,
            ask_levels=al,
        )

    def generate_historical(self, n_ticks: int, start_timestamp_ms: Optional[int] = None) -> list:
        if start_timestamp_ms is None:
            start_timestamp_ms = int(time.time() * 1000) - (n_ticks * self.config.tick_interval_ms)
        ticks, ts = [], start_timestamp_ms
        for _ in range(n_ticks):
            ticks.append(self.next_tick(timestamp_ms=ts))
            ts += self.config.tick_interval_ms
        return ticks

    def reset(self, seed: Optional[int] = None):
        self.current_price = self.config.initial_price
        self.current_regime = "normal"
        self._tick_count = 0
        self._seq = 0
        self.rng = np.random.default_rng(seed or self.config.seed)