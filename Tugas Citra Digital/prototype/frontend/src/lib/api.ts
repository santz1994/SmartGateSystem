/**
 * Typed HTTP client for SmartGateSystem Flask JSON API.
 * - Sends session cookies (credentials: "same-origin")
 * - Auto-injects X-CSRF-Token on mutating methods (POST, PUT, PATCH, DELETE)
 * - Redirects to /login on 401 via registered unauthorized handler
 */

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let currentCsrfToken = "";
let unauthorizedHandler: (() => void) | null = null;

export function setCsrfToken(token: string | null | undefined): void {
  if (typeof token === "string" && token.length > 0) {
    currentCsrfToken = token;
  }
}

export function getCsrfToken(): string {
  return currentCsrfToken;
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export class ApiError extends Error {
  readonly status: number;
  readonly data: unknown;

  constructor(status: number, message: string, data?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  skipAuthRedirect?: boolean;
}

export async function apiFetch<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { body, headers: customHeaders, skipAuthRedirect = false, ...rest } = options;
  const method = (rest.method || "GET").toUpperCase();
  const headers = new Headers(customHeaders);

  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }

  let preparedBody: BodyInit | undefined;
  if (body instanceof FormData || body instanceof Blob || typeof body === "string") {
    preparedBody = body;
  } else if (body !== undefined && body !== null) {
    headers.set("Content-Type", "application/json");
    preparedBody = JSON.stringify(body);
  }

  if (MUTATING_METHODS.has(method) && currentCsrfToken) {
    headers.set("X-CSRF-Token", currentCsrfToken);
  }

  const response = await fetch(path, {
    ...rest,
    method,
    headers,
    body: preparedBody,
    credentials: "same-origin",
  });

  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const parsed: unknown = isJson ? await response.json().catch(() => null) : await response.text();

  if (response.status === 401) {
    if (!skipAuthRedirect) {
      if (unauthorizedHandler) {
        unauthorizedHandler();
      } else if (typeof window !== "undefined" && !window.location.pathname.endsWith("/login")) {
        window.location.assign("/app/login");
      }
    }
    const msg = extractErrorMessage(parsed) || "Sesi berakhir. Silakan login kembali.";
    throw new ApiError(401, msg, parsed);
  }

  if (!response.ok) {
    const msg =
      extractErrorMessage(parsed) ||
      `Permintaan gagal (${response.status} ${response.statusText})`;
    throw new ApiError(response.status, msg, parsed);
  }

  return parsed as T;
}

function extractErrorMessage(payload: unknown): string | null {
  if (payload && typeof payload === "object") {
    const rec = payload as Record<string, unknown>;
    if (typeof rec.error === "string" && rec.error.trim()) return rec.error;
    if (typeof rec.message === "string" && rec.message.trim()) return rec.message;
  }
  return null;
}

export const api = {
  get: <T>(path: string, options?: ApiRequestOptions) =>
    apiFetch<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: ApiRequestOptions) =>
    apiFetch<T>(path, { ...options, method: "POST", body }),
  put: <T>(path: string, body?: unknown, options?: ApiRequestOptions) =>
    apiFetch<T>(path, { ...options, method: "PUT", body }),
  patch: <T>(path: string, body?: unknown, options?: ApiRequestOptions) =>
    apiFetch<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(path: string, options?: ApiRequestOptions) =>
    apiFetch<T>(path, { ...options, method: "DELETE" }),
};
