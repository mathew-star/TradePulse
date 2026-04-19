import Elysia from "elysia";
import { Prisma } from "@/generated/prisma/client";
import { AppError } from "./index";
import { appConfig } from "@/config/app";

export const errorHandler = new Elysia({ name: "handler.error" }).onError(
  ({ code, error, set }) => {
    // Known application error
    if (error instanceof AppError) {
      set.status = error.statusCode;
      return error.toJSON();
    }

    if (error instanceof Prisma.PrismaClientKnownRequestError) {
      switch (error.code) {
        // Unique constraint — e.g. inserting duplicate email
        case "P2002": {
          const fields =
            (error.meta?.target as string[] | undefined)?.join(", ") ?? "field";
          set.status = 409;
          return {
            error: {
              message: `A record with this ${fields} already exists`,
              code:    "CONFLICT",
            },
          };
        }
        // Record required by operation doesn't exist
        // e.g. update/delete on a row that was already deleted
        case "P2025":
          set.status = 404;
          return {
            error: { message: "Record not found", code: "NOT_FOUND" },
          };
        // Foreign key constraint failed
        // e.g. inserting an order that references a non-existent instrument_id
        case "P2003":
          set.status = 400;
          return {
            error: {
              message: "Referenced record does not exist",
              code:    "BAD_REQUEST",
            },
          };
        // Required value null in a non-nullable field
        case "P2011":
          set.status = 400;
          return {
            error: { message: "Required field is missing", code: "BAD_REQUEST" },
          };
        default:
          // Unknown Prisma error — log the code so we can handle it explicitly later
          console.error(`[Prisma KnownError] code=${error.code}`, error.message);
          set.status = 500;
          return {
            error: { message: "Database error", code: "INTERNAL_SERVER_ERROR" },
          };
      }
    }
 
    // Prisma validation error — wrong types passed to a query (programming error)
    if (error instanceof Prisma.PrismaClientValidationError) {
      console.error("[Prisma ValidationError]", error.message);
      set.status = 400;
      return {
        error: { message: "Invalid query", code: "BAD_REQUEST" },
      };
    }

    // Elysia built-in codes
    switch (code) {
      case "VALIDATION":
        set.status = 422;
        return {
          error: {
            message: "Validation failed",
            code: "VALIDATION_ERROR",
            details: error.message,
          },
        };

      case "NOT_FOUND":
        set.status = 404;
        return {
          error: {
            message: "Route not found",
            code: "NOT_FOUND",
          },
        };

      case "PARSE":
        set.status = 400;
        return {
          error: {
            message: "Failed to parse request body",
            code: "BAD_REQUEST",
          },
        };

      case "INVALID_COOKIE_SIGNATURE":
        set.status = 401;
        return {
          error: {
            message: "Invalid cookie signature",
            code: "UNAUTHORIZED",
          },
        };

      default:
        console.error(`[Unhandled Error] code=${code}`, error);
        set.status = 500;
        return {
          error: {
            message: "Internal server error",
            code: "INTERNAL_SERVER_ERROR",
            // Never expose stack in production
            ...(appConfig.isDev ? { stack: (error as Error).stack } : {}),
          },
        };
    }
  }
);