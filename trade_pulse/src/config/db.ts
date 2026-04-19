import { PrismaClient } from "@/generated/prisma/client";
import { PrismaPg } from "@prisma/adapter-pg";
import { env } from "./env";

declare global {
  var __prisma: PrismaClient | undefined;
}

const adapter = new PrismaPg(env.DATABASE_URL);

export const db =
  global.__prisma ??
  new PrismaClient({
    adapter,
    log: env.NODE_ENV === "development" ? ["query", "warn", "error"] : ["error"],
  });

if (env.NODE_ENV !== "production") {
  global.__prisma = db;
}

export async function connectDB() {
  await db.$connect();
  console.log("✓ Database connected");
}

export async function disconnectDB() {
  await db.$disconnect();
}