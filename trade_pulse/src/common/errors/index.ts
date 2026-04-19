export const ERROR_CODES = {
  BAD_REQUEST: "BAD_REQUEST",
  UNAUTHORIZED: "UNAUTHORIZED",
  FORBIDDEN: "FORBIDDEN",
  NOT_FOUND: "NOT_FOUND",
  CONFLICT: "CONFLICT",
  VALIDATION_ERROR: "VALIDATION_ERROR",
  TOO_MANY_REQUESTS: "TOO_MANY_REQUESTS",

  
  EMAIL_ALREADY_REGISTERED: "EMAIL_ALREADY_REGISTERED",
  INVALID_CREDENTIALS: "INVALID_CREDENTIALS",
  ACCOUNT_DEACTIVATED: "ACCOUNT_DEACTIVATED",


  MISSING_TOKEN: "MISSING_TOKEN",
  INVALID_TOKEN: "INVALID_TOKEN",
  REFRESH_TOKEN_MISUSE: "REFRESH_TOKEN_MISUSE",

  INTERNAL: "INTERNAL_SERVER_ERROR",
  SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
} as const;


export type ErrorCode = (typeof ERROR_CODES)[keyof typeof ERROR_CODES];

export class AppError extends Error {
  constructor(
    public readonly message: string,
    public readonly code: ErrorCode,
    public readonly statusCode: number,
    public readonly details?: unknown
  ) {
    super(message);
    this.name = "AppError";
  }

  toJSON() {
    return {
      error: {
        message: this.message,
        code: this.code,
        ...(this.details ? { details: this.details } : {}),
      },
    };
  }
}

// ── Shorthand factories ──────────────────────────────────────────────────────

export const Errors = {
  badRequest: (msg = "Bad request", details?: unknown) =>
    new AppError(msg, ERROR_CODES.BAD_REQUEST, 400, details),

  unauthorized: (msg = "Unauthorized") =>
    new AppError(msg, ERROR_CODES.UNAUTHORIZED, 401),

  missingToken: (msg = "Missing or malformed Authorization header") =>
  new AppError(msg, ERROR_CODES.MISSING_TOKEN, 401),

  invalidToken: (msg = "Token is invalid or has expired") =>
    new AppError(msg, ERROR_CODES.INVALID_TOKEN, 401),

  refreshTokenMisuse: (msg = "Refresh tokens cannot be used for API access") =>
    new AppError(msg, ERROR_CODES.REFRESH_TOKEN_MISUSE, 401),


  forbidden: (msg = "Forbidden") =>
    new AppError(msg, ERROR_CODES.FORBIDDEN, 403),

  notFound: (resource = "Resource") =>
    new AppError(`${resource} not found`, ERROR_CODES.NOT_FOUND, 404),

  conflict: (msg = "Conflict") =>
    new AppError(msg, ERROR_CODES.CONFLICT, 409),



  validation: (details: unknown) =>
    new AppError("Validation failed", ERROR_CODES.VALIDATION_ERROR, 422, details),

  internal: (msg = "Internal server error") =>
    new AppError(msg, ERROR_CODES.INTERNAL, 500),

  toomanyresquest:(msg = "Too Many Requests")=>
    new AppError(msg,ERROR_CODES.TOO_MANY_REQUESTS,429),


  emailAlreadyRegistered: () =>
  new AppError(
    "An account with this email already exists",
    ERROR_CODES.EMAIL_ALREADY_REGISTERED,
    409
  ),

  invalidCredentials: () =>
    new AppError(
      "Invalid email or password",
      ERROR_CODES.INVALID_CREDENTIALS,
      401
    ),

  accountDeactivated: () =>
    new AppError(
      "This account has been deactivated",
      ERROR_CODES.ACCOUNT_DEACTIVATED,
      403
    ),

} as const;