import pino from "pino";
import { appConfig } from "@/config/app";

export const logger = pino({
  level: appConfig.isDev ? "debug" : "info",

  transport: appConfig.isDev
    ? {
        target: "pino-pretty",
        options: {
          colorize: true,
        },
      }
    : undefined,

  base: {
    service: "trade-pulse-api",
  },
});