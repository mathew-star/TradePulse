"""
Symbol Registry — GBM calibration parameters for known instruments.

IMPORTANT DESIGN DECISION:
These presets are NOT the source of truth for which symbols exist.
That lives in TradePulse's instruments table.

These are the GBM engine parameters (drift, volatility, initial price)
used when simulating a symbol. If TradePulse registers a symbol we
don't have a preset for, we use DEFAULT_GBM_PARAMS as a fallback.

The asset_class from TradePulse drives which defaults we apply:
  - crypto  → high vol, 24/7 trading
  - equity  → medium vol, market hours
  - forex   → very low vol, weekday hours
"""

from .gbm_engine import GBMConfig

# ─── GBM Calibration Presets ──────────────────────────────────────────────────
# Keyed by symbol. Approximate annualized figures from historical data.
# These are defaults — TradePulse can override any param when registering.

GBM_PRESETS: dict[str, dict] = {
    # Equities
    "AAPL":  {"initial_price": 185.0,    "annual_drift": 0.12, "annual_volatility": 0.28},
    "MSFT":  {"initial_price": 415.0,    "annual_drift": 0.14, "annual_volatility": 0.25},
    "GOOGL": {"initial_price": 175.0,    "annual_drift": 0.11, "annual_volatility": 0.27},
    "AMZN":  {"initial_price": 195.0,    "annual_drift": 0.13, "annual_volatility": 0.30},
    "NVDA":  {"initial_price": 875.0,    "annual_drift": 0.25, "annual_volatility": 0.60},
    "TSLA":  {"initial_price": 215.0,    "annual_drift": 0.08, "annual_volatility": 0.65},

    # Crypto
    "BTCUSD": {"initial_price": 67000.0, "annual_drift": 0.30, "annual_volatility": 0.80},
    "ETHUSD": {"initial_price": 3500.0,  "annual_drift": 0.25, "annual_volatility": 0.90},
    "SOLUSD": {"initial_price": 175.0,   "annual_drift": 0.40, "annual_volatility": 1.20},

    # Forex
    "EURUSD": {"initial_price": 1.0850,  "annual_drift": 0.01, "annual_volatility": 0.07},
    "GBPUSD": {"initial_price": 1.2700,  "annual_drift": 0.00, "annual_volatility": 0.08},
    "USDJPY": {"initial_price": 149.50,  "annual_drift": 0.02, "annual_volatility": 0.09},
}

# ─── Asset-class defaults ─────────────────────────────────────────────────────
# Used when a symbol is registered that has no entry in GBM_PRESETS.
# TradePulse sends us the asset_class so we can pick sensible defaults.

ASSET_CLASS_DEFAULTS: dict[str, dict] = {
    "crypto": {
        "initial_price": 100.0,
        "annual_drift":  0.20,
        "annual_volatility": 0.80,
    },
    "equity": {
        "initial_price": 100.0,
        "annual_drift":  0.10,
        "annual_volatility": 0.30,
    },
    "forex": {
        "initial_price": 1.0,
        "annual_drift":  0.01,
        "annual_volatility": 0.08,
    },
}

DEFAULT_GBM_PARAMS = ASSET_CLASS_DEFAULTS["equity"]  # final fallback


def get_gbm_params(
    symbol: str,
    asset_class: str | None = None,
    **overrides,
) -> dict:
    """
    Resolve GBM parameters for a symbol.

    Priority order (highest to lowest):
      1. Explicit overrides passed by the caller
      2. Symbol-specific preset in GBM_PRESETS
      3. Asset-class defaults (if asset_class provided)
      4. DEFAULT_GBM_PARAMS (equity-like)

    This lets TradePulse say "simulate BTCUSD, but start at 70000"
    and we'll use all the other BTC calibration params unchanged.
    """
    # Start from asset-class defaults or global default
    if asset_class and asset_class in ASSET_CLASS_DEFAULTS:
        base = dict(ASSET_CLASS_DEFAULTS[asset_class])
    else:
        base = dict(DEFAULT_GBM_PARAMS)

    # Layer on symbol-specific preset if we have one
    if symbol in GBM_PRESETS:
        base.update(GBM_PRESETS[symbol])

    # Caller overrides win everything
    base.update(overrides)
    return base


def create_config(
    symbol: str,
    tick_interval_ms: int = 100,
    seed: int | None = None,
    asset_class: str | None = None,
    **overrides,
) -> GBMConfig:
    """
    Create a GBMConfig for any symbol — known preset or unknown.

    Unlike the old version, this no longer raises ValueError for unknown symbols.
    Unknown symbols get asset_class defaults, which is the correct behaviour
    when TradePulse registers a new instrument we haven't hand-calibrated yet.
    """
    params = get_gbm_params(symbol, asset_class=asset_class, **overrides)
    return GBMConfig(
        symbol=symbol,
        tick_interval_ms=tick_interval_ms,
        seed=seed,
        **params,
    )


def get_preset_symbols() -> list[str]:
    """Symbols we have hand-calibrated presets for."""
    return list(GBM_PRESETS.keys())