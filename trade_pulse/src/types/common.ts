// ── API response shapes ──────────────────────────────────────────────────────

export interface ApiResponse<T> {
  data: T;
  meta?: Record<string, unknown>;
}

export interface PaginatedResponse<T> {
  data: T[];
  meta: {
    page: number;
    limit: number;
    total: number;
    totalPages: number;
  };
}

export interface ApiError {
  error: {
    message: string;
    code: string;
    details?: unknown;
  };
}

// ── Service result (avoids throw/catch in service layer) ─────────────────────

export type Ok<T> = { success: true; data: T };
export type Fail = { success: false; message: string; code: string; status: number };
export type Result<T> = Ok<T> | Fail;

export const ok = <T>(data: T): Ok<T> => ({ success: true, data });
export const fail = (message: string, code: string, status: number): Fail => ({
  success: false, message, code, status,
});

// ── Pagination query params ──────────────────────────────────────────────────

export interface PaginationQuery {
  page?: number;
  limit?: number;
}

//JWT
type JwtPayload = {
  sub: number;        // internal user.id (INT)
  publicId: string;   // external reference
  role: "user" | "admin";
};

