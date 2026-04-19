import { env } from "./env";

export const appConfig = {
  name: "Trade Pulse",
  version: "1.0.0",
  description: "Tradepules",
  port: env.PORT,
  isDev: env.NODE_ENV === "development",
  isProd: env.NODE_ENV === "production",
} as const;