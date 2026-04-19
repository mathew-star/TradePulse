"""
TradeSim admin router — internal endpoints called by TradePulse only.

These are NOT exposed to end users. In production, put this behind
a private network or add a shared secret header check.

Routes:
  POST /admin/instruments/register   ← TradePulse calls this on startup
  POST /admin/symbols                ← single-symbol registration (kept for compat)
  DELETE /admin/symbols/{symbol}     ← deregister
  POST /admin/pause                  ← pause all
  POST /admin/resume                 ← resume all
  POST /admin/shock                  ← apply correlated market shock
"""

from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel
from typing import Optional
from app.src.services.simulator_service import SimulatorService

router = APIRouter(prefix="/admin", tags=["admin"])


class InstrumentPayload(BaseModel):
    """
    Matches the shape TradePulse sends from its instruments table.
    Exactly what register_instrument() in SimulatorService expects.
    """
    symbol:      str
    assetClass:  str                     # "crypto" | "equity" | "forex"
    displayName: Optional[str] = None
    isActive:    bool = True

class SingleSymbolPayload(BaseModel):
    symbol:     str
    assetClass: Optional[str] = None
    seed:       Optional[int] = None
    # Allow drift/vol overrides for dev/testing
    annual_drift:      Optional[float] = None
    annual_volatility: Optional[float] = None
    initial_price:     Optional[float] = None

class ShockPayload(BaseModel):
    log_return: float   # e.g. -0.02 for a -2% correlated crash


#Factory

def create_admin_router(service: SimulatorService) -> APIRouter:
    """
    Returns the router wired to the given SimulatorService instance.
    Call this in your FastAPI app factory and .include_router() the result.
    """

    # POST  /instruments/register 
    # Called by TradePulse on startup with all active instruments.
    # This is the primary entrypoint for the TradePulse → TradeSim sync.

    @router.post("/instruments/register")
    async def register_instruments(instruments: list[InstrumentPayload]):
        """
        Bulk-register instruments from TradePulse.
        Idempotent — calling with already-registered symbols is safe (no-op per symbol).
        """
        if not instruments:
            return {"registered": [], "skipped": [], "total": 0}

        registered = []
        skipped    = []
        errors     = []

        for inst in instruments:
            try:
                sym = inst.symbol.upper()
                already_exists = service.get_simulator(sym) is not None

                service.register_instrument(inst.dict())

                if already_exists:
                    skipped.append(sym)
                else:
                    registered.append(sym)
            except Exception as e:
                errors.append({"symbol": inst.symbol, "error": str(e)})

        response = {
            "registered": registered,
            "skipped":    skipped,
            "total":      len(registered),
        }
        if errors:
            response["errors"] = errors

        return response

    # POST /admin/symbols 
    # Single-symbol registration. Kept for manual testing and backwards compat.

    @router.post("/symbols")
    async def add_symbol(payload: SingleSymbolPayload):
        """Register a single symbol. Useful for dev/testing without TradePulse."""
        overrides = {}
        if payload.annual_drift      is not None: overrides["annual_drift"]      = payload.annual_drift
        if payload.annual_volatility is not None: overrides["annual_volatility"] = payload.annual_volatility
        if payload.initial_price     is not None: overrides["initial_price"]     = payload.initial_price

        sim = service.add_symbol(
            payload.symbol,
            seed=payload.seed,
            asset_class=payload.assetClass,
            **overrides,
        )
        return {
            "symbol":  payload.symbol.upper(),
            "status":  "registered",
            "paused":  sim.paused,
            "price":   sim.config.initial_price,
        }

    #  DELETE /admin/symbols/{symbol} 

    @router.delete("/symbols/{symbol}")
    async def remove_symbol(symbol: str):
        removed = service.remove_symbol(symbol)
        if not removed:
            raise HTTPException(status_code=404, detail=f"Symbol {symbol} not found")
        return {"symbol": symbol.upper(), "status": "removed"}

    #─ POST /admin/pause 

    @router.post("/pause")
    async def pause_all():
        service.pause_all()
        return {"status": "paused", "symbols": service.get_all_symbols()}

    # POST /admin/resume 

    @router.post("/resume")
    async def resume_all():
        service.resume_all()
        return {"status": "resumed", "symbols": service.get_all_symbols()}

    #  POST /admin/shock 

    @router.post("/shock")
    async def market_shock(payload: ShockPayload):
        """
        Apply a correlated price shock to all symbols simultaneously.
        log_return = -0.02 means ~-2% instantaneous reprice on everything.
        Useful for testing risk engine and stop-loss behaviour.
        """
        service.apply_market_shock(payload.log_return)
        pct = (pow(2.718281828, payload.log_return) - 1) * 100
        return {
            "log_return": payload.log_return,
            "approx_pct": round(pct, 2),
            "affected":   service.get_all_symbols(),
        }

    return router