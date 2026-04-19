import { app } from "@/app";
import { env } from "./config/env";
import { connectDB, disconnectDB } from "./config/db";
import { appConfig } from "./config/app";

import { waitForTradeSim, syncInstrumentsWithTradeSim } from "@/startup/instrument-sync";



async function bootstrap() {
  await connectDB(); // no-op in Phase 1, live in Phase 2

  app.listen({
    port:env.PORT,
    hostname: "0.0.0.0"
  });

  console.log(`
╔══════════════════════════════════════════════╗
║   ${appConfig.name.padEnd(43)}║
╠══════════════════════════════════════════════╣
║  ENV   ${env.NODE_ENV.padEnd(38)}║
║  REST  http://localhost:${env.PORT}/api/v1          
║  Docs  http://localhost:${env.PORT}/docs             
║  WS    ws://localhost:${env.PORT}/ws/room/:roomId  
╚══════════════════════════════════════════════╝
  `);
}

(async () => {
  try {
    // Step 1: Wait for TradeSim
    await waitForTradeSim();
 
    // Step 2: Push our instruments to TradeSim
    // After this call, TradeSim is ticking BTCUSD, AAPL, ETHUSD, EURUSD etc.
    await syncInstrumentsWithTradeSim();
 
    // Step 3: Start Kafka consumer
    // Safe now — TradeSim is already producing to price.tick topic
    // const { startTickConsumer } = await import("@/consumers/tickConsumer");
    // await startTickConsumer();
 
    console.log("  Startup complete. All systems running.\n");
  } catch (err) {
    console.error("  Startup failed:", err);
    process.exit(1);
  }
})();
 


bootstrap().catch(async (err) => {
  console.error("[Fatal] Startup failed:", err);
  await disconnectDB();
  process.exit(1);
});

// Graceful shutdown
process.on("SIGINT", async () => {
  console.log("\n[Shutdown] SIGINT received");
  await disconnectDB();
  process.exit(0);
});

process.on("SIGTERM", async () => {
  console.log("[Shutdown] SIGTERM received");
  await disconnectDB();
  process.exit(0);
});