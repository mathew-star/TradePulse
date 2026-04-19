import { db } from "@/config/db";
import { GetInstrumentsQuery } from "./instrument.schema";


export const instrumentService={
    async getInstruments(query:GetInstrumentsQuery){
        const where:any={}
        
        if (query.isActive !== undefined){
            where.isActive=query.isActive

        }
        if (query.assetClass) {
        where.assetClass = query.assetClass;
        }

        return db.instrument.findMany({
            where,
            orderBy:{symbol:"asc"},
            select: {
                publicId: true,
                symbol: true,
                baseCurrency: true,
                quoteCurrency: true,
                assetClass: true,
                displayName: true,
                tickSize: true,
                lotSize: true,
                minQuantity: true,
                maxQuantity: true,
                maxLeverage: true,
                marginRate: true,
                isActive: true,
            },
        })

    },


    async getInstrumentBySymbol(symbol: string) {
    const instrument = await db.instrument.findUnique({
      where: { symbol },
      select: {
        publicId: true,
        symbol: true,
        baseCurrency: true,
        quoteCurrency: true,
        assetClass: true,
        displayName: true,
        tickSize: true,
        lotSize: true,
        minQuantity: true,
        maxQuantity: true,
        maxLeverage: true,
        marginRate: true,
        isActive: true,
        tradingHours: true,
        simulationConfig: true,
      },
    });

    if (!instrument) {
      throw new Error("Instrument not found");
    }

    return instrument;
  },


}