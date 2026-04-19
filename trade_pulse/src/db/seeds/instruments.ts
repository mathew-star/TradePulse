import { db } from "@/config/db"

// Normalize + map seed data to Prisma schema
const INSTRUMENTS = [
  {
    symbol: "BTCUSD",
    baseCurrency: "BTC",
    quoteCurrency: "USD",
    assetClass: "crypto",
    displayName: "Bitcoin / US Dollar",
    tickSize: "0.50",
    lotSize: "0.00001",
    minQuantity: "0.001",
    maxQuantity: "100",
    isActive: true,
    tradingHours: { always_open: true },
    simulationConfig: {
      initialPrice: 67000,
      volatilityAnnual: 0.8,
      driftAnnual: 0.15,
    },
  },
  {
    symbol: "ETHUSD",
    baseCurrency: "ETH",
    quoteCurrency: "USD",
    assetClass: "crypto",
    displayName: "Ethereum / US Dollar",
    tickSize: "0.01",
    lotSize: "0.001",
    minQuantity: "0.01",
    maxQuantity: "1000",
    isActive: true,
    tradingHours: { always_open: true },
    simulationConfig: {
      initialPrice: 3500,
      volatilityAnnual: 0.9,
      driftAnnual: 0.2,
    },
  },
  {
    symbol: "AAPL",
    baseCurrency: "AAPL",
    quoteCurrency: "USD",
    assetClass: "equity",
    displayName: "Apple Inc.",
    tickSize: "0.01",
    lotSize: "1",
    minQuantity: "1",
    maxQuantity: "10000",
    isActive: true,
    tradingHours: {
      open: "09:30",
      close: "16:00",
      timezone: "America/New_York",
    },
    simulationConfig: {
      initialPrice: 185,
      volatilityAnnual: 0.28,
      driftAnnual: 0.12,
    },
  },
  {
    symbol: "EURUSD",
    baseCurrency: "EUR",
    quoteCurrency: "USD",
    assetClass: "forex",
    displayName: "Euro / US Dollar",
    tickSize: "0.00001",
    lotSize: "1000",
    minQuantity: "1000",
    maxQuantity: "10000000",
    isActive: true,
    tradingHours: { always_open: true },
    simulationConfig: {
      initialPrice: 1.085,
      volatilityAnnual: 0.07,
      driftAnnual: 0.0,
    },
  },
];


export async function SeedInstruments(){
    console.log("Instrument seeding started ")
    
    for (const instrument of INSTRUMENTS){
      await db.instrument.upsert({
        where: {symbol:instrument.symbol},
        update:{},
        create: {
          symbol:instrument.symbol,
          baseCurrency: instrument.baseCurrency,
          quoteCurrency: instrument.quoteCurrency,
          assetClass: instrument.assetClass as any,
          displayName: instrument.displayName,
          tickSize: instrument.tickSize,
        lotSize: instrument.lotSize,
        minQuantity: instrument.minQuantity,
        maxQuantity: instrument.maxQuantity,

        isActive: instrument.isActive,
        tradingHours: instrument.tradingHours,

        // optional if you add column
        simulationConfig: instrument.simulationConfig,
        }
      })
    }

    console.log("Instruments seeded successfully");
}