/**
 * Instrument sync — runs once at TradePulse startup.
 *
 * Fetches all active instruments from PostgreSQL and registers them
 * with TradeSim so it knows what to simulate.
 *
 * This is the ONLY place that bridges TradePulse's instrument registry
 * and TradeSim's simulation engine. TradeSim never touches our DB.
 *
 * File: src/startup/instrument-sync.ts
 */

import { db } from "@/config/db";
import { env } from "@/config/env";

// TradeSim API client (thin wrapper) 

const TRADESIM_BASE = env.TRADESIM_URL ?? "http://localhost:8000";

async function tradeSimPost(path: string, body: unknown): Promise<Response> {
  const res = await fetch(`${TRADESIM_BASE}${path}`, {
    method:  "POST",
    headers: { "Content-Type": "application/json" },
    body:    JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`TradeSim ${path} failed: ${res.status} ${text}`);
  }
  return res;
}

// Instrument shape sent to TradeSim 
// This is exactly what TradeSim's register_instrument() expects.
// We map from Prisma's camelCase to this shape.

interface TradeSimInstrument {
  symbol:      string;
  assetClass:  string;
  displayName: string | null;
  isActive:    boolean;
  // TradeSim derives GBM params from symbol presets + assetClass defaults.
  // We don't send drift/volatility — those are simulation internals.
}

// Main sync function 

export async function syncInstrumentsWithTradeSim(): Promise<void> {
  // 1. Fetch all active instruments from our DB
  const instruments = await db.instrument.findMany({
    where:  { isActive: true },
    select: {
      symbol:      true,
      assetClass:  true,
      displayName: true,
      isActive:    true,
    },
    orderBy: { symbol: "asc" },
  });

  if (instruments.length === 0) {
    console.warn("[InstrumentSync] No active instruments found in DB — nothing to register");
    return;
  }

  console.log(`[InstrumentSync] Registering ${instruments.length} instruments with TradeSim...`);

  // 2. Send the full list in one bulk call
  // TradeSim's register_instruments() handles the list and skips dupes
  const payload: TradeSimInstrument[] = instruments.map((inst) => ({
    symbol:      inst.symbol,
    assetClass:  inst.assetClass,   // "crypto" | "equity" | "forex"
    displayName: inst.displayName,
    isActive:    inst.isActive,
  }));

  await tradeSimPost("/admin/instruments/register", payload);

  console.log(`[InstrumentSync] Done. Registered: ${instruments.map((i) => i.symbol).join(", ")}`);
}

//  TradeSim health check 

export async function waitForTradeSim(
  maxRetries = 10,
  delayMs    = 2000,
): Promise<void> {
  for (let attempt = 1; attempt <= maxRetries; attempt++) {
    try {
      const res = await fetch(`${TRADESIM_BASE}/api/v1/health`);
      if (res.ok) {
        console.log(`[InstrumentSync] TradeSim is up at ${TRADESIM_BASE}`);
        return;
      }
    } catch {
      // TradeSim not up yet
    }
    console.log(`[InstrumentSync] Waiting for TradeSim... (${attempt}/${maxRetries})`);
    await new Promise((r) => setTimeout(r, delayMs));
  }
  throw new Error(`TradeSim not reachable at ${TRADESIM_BASE} after ${maxRetries} attempts`);
}