import { Elysia } from "elysia";
import { instrumentService } from "./instrument.service";
import {
  GetInstrumentsQuerySchema,
  GetInstrumentParamsSchema,
} from "./instrument.schema";
import { jwtPlugin, authGuard } from "@/plugins/jwt.plugin";
import { apiRateLimit } from "@/plugins/rate-limit.plugin";
import { withTag } from "@/utils/api-detail";

const instrumentTag = withTag("Instruments");

export const instrumentModule = new Elysia({prefix:"/instruments"})

    .get("",async({query})=>{
        const parsed = GetInstrumentsQuerySchema.parse(query)

        const instruments= await instrumentService.getInstruments(parsed)

         return {
        success: true,
        data: instruments,
        };

        
    },
    instrumentTag({
            summary:"Get all Instruments"
        })
)

    // GET /instruments/:symbol
  .get("/:symbol", async ({ params }) => {
    const { symbol } = GetInstrumentParamsSchema.parse(params);

    const instrument = await instrumentService.getInstrumentBySymbol(symbol);

    return {
      success: true,
      data: instrument,
    };
  },
  instrumentTag({
            summary:"Get Instrument by symbol"
        }));

export const InstrumentModRateLimit = new Elysia({ name: "instrument.module" })
  .use(apiRateLimit)
  .use(instrumentModule);