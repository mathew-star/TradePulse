import { randomUUID } from "crypto";

export function createRequestContext() {
  return {
    requestId: randomUUID(),
    startTime: Date.now(),
  };
}