import {z} from "zod"

export const GetInstrumentsQuerySchema = z.object({
    isActive:z
        .string()
        .optional()
        .transform((val) => (val === "true" ? true : val === "false" ? false : undefined)),
    assetClass: z.string().optional(),
})


export type GetInstrumentsQuery = z.infer<typeof GetInstrumentsQuerySchema>;


export const GetInstrumentParamsSchema = z.object({
  symbol: z.string().min(1),
});

export type GetInstrumentParams = z.infer<typeof GetInstrumentParamsSchema>;