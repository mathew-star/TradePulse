import { t } from "elysia";

const envSchema = {
  NODE_ENV: t.Union([
    t.Literal("development"),
    t.Literal("production"),
    t.Literal("test"),
  ]),
  PORT: t.String({ default: "3000" }),
  DATABASE_URL: t.String(),
  JWT_SECRET: t.String({ minLength: 32 }),
  JWT_EXPIRES_IN: t.String({ default: "7d" }),
  CORS_ORIGIN: t.String({ default: "*" }),
  TRADESIM_URL: t.String({default:"http://localhost:8001"}),
};

// Validate at startup — crash early on missing env vars
const missing = Object.keys(envSchema).filter(
  (key) => !process.env[key] && !(envSchema as any)[key].default
);

if (missing.length > 0) {
  throw new Error(`Missing required environment variables: ${missing.join(", ")}`);
}

export const env = {
  NODE_ENV: process.env.NODE_ENV as "development" | "production" | "test",
  PORT: Number(process.env.PORT ?? 3000),
  DATABASE_URL: process.env.DATABASE_URL!,
  JWT_SECRET: process.env.JWT_SECRET!,
  JWT_EXPIRES_IN: process.env.JWT_EXPIRES_IN ?? "7d",
  CORS_ORIGIN: process.env.CORS_ORIGIN ?? "*",
  TRADESIM_URL:process.env.TRADESIM_URL ?? "http://localhost:8001"
} as const;


export type Env = typeof env;