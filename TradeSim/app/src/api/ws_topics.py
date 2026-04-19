"""WebSocket topic validation and helpers."""

RESOLUTIONS = ("1s", "1m", "1h", "1d")


def validate_subscribe_topic(topic: str, active_symbols: set[str]) -> str | None:
    """
    Return error message if topic is invalid, else None.
    Topics: ticks:{SYMBOL}, bars:{SYMBOL}:{RES}
    """
    if not topic or not isinstance(topic, str):
        return "topic required"
    t = topic.strip()
    if t.startswith("ticks:"):
        sym = t.split(":", 1)[1].upper()
        if not sym:
            return "ticks:{SYMBOL} — missing symbol"
        if sym not in active_symbols:
            return f"symbol not active: {sym}"
        return None
    if t.startswith("bars:"):
        parts = t.split(":")
        if len(parts) != 3:
            return "bars:{SYMBOL}:{RES} e.g. bars:BTCUSD:1m"
        _, sym, res = parts
        sym = sym.upper()
        if sym not in active_symbols:
            return f"symbol not active: {sym}"
        if res not in RESOLUTIONS:
            return f"resolution must be one of {list(RESOLUTIONS)}"
        return None
    return f"unknown topic pattern: use ticks:SYMBOL or bars:SYMBOL:RES"


def tick_ws_payload(tick) -> dict:
    return {
        "symbol": tick.symbol,
        "price": tick.price,
        "bid": tick.bid,
        "ask": tick.ask,
        "volume": tick.volume,
        "spread_bps": tick.spread_bps,
        "regime": tick.regime,
        "is_jump": tick.is_jump,
        "timestamp_ms": tick.timestamp_ms,
        "seq": tick.seq,
        "bid_levels": tick.bid_levels,
        "ask_levels": tick.ask_levels,
    }
