import type { ZodSchema, z } from "zod";
import { Errors } from "@/common/errors";

// ─── validate() 
// Parses and validates `data` against a Zod schema.
// On success: returns the parsed, coerced, transformed data (fully typed).
// On failure: throws Errors.validation() with field-level error details —
//             caught by the global errorHandler and returned as 422.
//
// Usage in any handler or service:
//   const input = validate(RegisterSchema, body)
//   // input is fully typed as RegisterInput — no `as` cast needed

export function validate<T extends ZodSchema>(schema: T, data: unknown): z.infer<T> {
  const result = schema.safeParse(data);

  if (!result.success) {
    // Transform Zod's error format into a flat field → messages map
    const fieldErrors: Record<string, string[]> = {};
    for (const issue of result.error.issues) {
      const field = issue.path.join(".") || "root";
      if (!fieldErrors[field]) fieldErrors[field] = [];
      fieldErrors[field].push(issue.message);
    }
    throw Errors.validation(fieldErrors);
  }

  return result.data;
}