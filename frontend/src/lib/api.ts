﻿import { buildValidationMessage } from "@/lib/validationMessage";

const ACCESS_TOKEN_KEY = "elevare_access_token";

export interface FastApiValidationItem {
  loc: (string | number)[];
  msg: string;
  type: string;
}

export interface ErrorDetailItem {
  field: string;
  message: string;
}

export interface ApiErrorBody {
  // Plain FastAPI HTTPException responses (auth/login, request-validation
  // errors) use this shape.
  detail?: string | FastApiValidationItem[];
  // Our own PlatformError-raised business errors (backend/app/core/
  // exceptions.py, handled in exception_handler.py) use this shape instead:
  // {code, status, message, details}. `code` is the machine-readable
  // upper-snake-case identifier (e.g. "EMPLOYEE_ALREADY_HAS_LOGIN",
  // "MEMBERSHIP_DEACTIVATED") — several of these share an HTTP status code,
  // so callers that need to tell them apart should branch on `code`, not
  // just `status`.
  code?: string;
  message?: string;
  details?: ErrorDetailItem[];
}

export class ApiError extends Error {
  status: number;
  /** Machine-readable error code from a PlatformError response, e.g. "EMPLOYEE_ALREADY_HAS_LOGIN". Empty string if the backend didn't send one (plain FastAPI errors don't). */
  code: string;
  fieldErrors: Record<string, string>;

  constructor(status: number, body: ApiErrorBody) {
    let message = "Request failed";
    let code = "";
    const fieldErrors: Record<string, string> = {};

    if (body && typeof body === "object" && typeof body.code === "string" && typeof body.message === "string") {
      // {code, status, message, details} — our own PlatformError errors.
      message = body.message;
      code = body.code;
      if (Array.isArray(body.details)) {
        body.details.forEach(function (item) {
          fieldErrors[item.field] = item.message;
        });
        // "Validation failed" alone tells nobody what to fix, so say which field and why.
        if (code === "VALIDATION_ERROR") {
          const readable = buildValidationMessage(body.details);
          if (readable !== "") {
            message = readable;
          }
        }
      }
    } else if (body && typeof body === "object" && body.detail) {
      // {detail} — plain FastAPI HTTPException / request-validation errors.
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        const msgs: string[] = [];
        body.detail.forEach(function (item) {
          msgs.push(item.msg);
          const field = item.loc && item.loc.length > 0 ? String(item.loc[item.loc.length - 1]) : "form";
          fieldErrors[field] = item.msg;
        });
        if (msgs.length > 0) {
          message = msgs.join(" ");
        }
      }
    }

    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
  }
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACCESS_TOKEN_KEY);
}

// The company this session acts for: the access token carries it (`org_id`). Read here so screens
// pick the membership (and so the role) that matches it when a person belongs to several companies.
export function currentOrganizationId(): string | null {
  const token = getAccessToken();
  if (!token) return null;
  try {
    const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const parsed = JSON.parse(window.atob(payload));
    return typeof parsed.org_id === "string" ? parsed.org_id : null;
  } catch {
    return null;
  }
}

// From a person's memberships, the active one for the company in the current token; if the token
// names none of them (or cannot be read), the first active one.
export function pickActiveMembership<T extends { deactivated_at: string | null; organization: { id: string } }>(
  memberships: T[]
): T | null {
  const active = memberships.filter(function (m) {
    return !m.deactivated_at;
  });
  const orgId = currentOrganizationId();
  if (orgId) {
    const match = active.find(function (m) {
      return m.organization.id === orgId;
    });
    if (match) return match;
  }
  return active.length > 0 ? active[0] : null;
}

export function setAccessToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(ACCESS_TOKEN_KEY, token);
}

export function clearAccessToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
}

interface ApiFetchOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  skipAuth?: boolean;
  /** Internal. Set when retrying once after a token refresh. Do not pass this in yourself. */
  _isRetry?: boolean;
}

interface TokenResponse {
  access_token: string;
  token_type: string;
}

// Access tokens are short-lived (15 minutes — see backend/app/core/config.py).
// The refresh token itself lives in an httpOnly cookie set by /auth/login, so
// it's never touched directly here; the browser sends it automatically
// because every fetch below already uses credentials: "include". When a
// request comes back 401, we try POST /auth/refresh once to mint a fresh
// access token and replay the original call, instead of surfacing a bare
// "Request failed" the moment 15 minutes have passed on any screen.
let refreshPromise: Promise<string> | null = null;

async function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = doFetch<TokenResponse>("/auth/refresh", { method: "POST", skipAuth: true })
      .then(function (data) {
        setAccessToken(data.access_token);
        return data.access_token;
      })
      .finally(function () {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

// Tries to restore a signed-in session from the refresh cookie, quietly: true means the
// person is signed in (a fresh access token is stored), false means they are not. Unlike
// apiFetch it never redirects, so it is safe to call on the login page. It shares the same
// in-flight call as the automatic refresh, so two callers never race each other.
export async function restoreSession(): Promise<boolean> {
  try {
    await refreshAccessToken();
    return true;
  } catch {
    return false;
  }
}

async function doFetch<T>(path: string, options: ApiFetchOptions): Promise<T> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL;

  if (!baseUrl) {
    throw new Error("NEXT_PUBLIC_API_URL is not set. Add it to .env.local.");
  }

  // _isRetry rides along in ...rest below and is simply ignored by fetch()
  // (it isn't a real RequestInit field) — it only exists so apiFetch can
  // tell this call apart from a first attempt, see below.
  const { body, skipAuth, headers, ...rest } = options;

  const finalHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...(headers as Record<string, string> | undefined),
  };

  if (!skipAuth) {
    const token = getAccessToken();
    if (token) {
      finalHeaders["Authorization"] = "Bearer " + token;
    }
  }

  const response = await fetch(baseUrl + path, {
    ...rest,
    headers: finalHeaders,
    credentials: "include",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const text = await response.text();
  const data = text ? JSON.parse(text) : null;

  if (!response.ok) {
    const errorBody: ApiErrorBody = data && typeof data === "object" ? data : {};
    throw new ApiError(response.status, errorBody);
  }

  return data as T;
}

export async function apiFetch<T = unknown>(path: string, options: ApiFetchOptions = {}): Promise<T> {
  try {
    return await doFetch<T>(path, options);
  } catch (err) {
    const canRetryWithRefresh =
      err instanceof ApiError &&
      err.status === 401 &&
      !options.skipAuth &&
      !options._isRetry &&
      path !== "/auth/refresh" &&
      path !== "/auth/login";

    if (!canRetryWithRefresh) {
      throw err;
    }

    try {
      await refreshAccessToken();
    } catch (refreshError) {
      // "Too many attempts" says nothing about the session: keep the person signed in and show it.
      if (refreshError instanceof ApiError && refreshError.status === 429) {
        throw refreshError;
      }
      // The refresh token is gone or expired too — there's no session left
      // to recover. Clear the stale access token and send the person back
      // to log in rather than leaving every screen stuck on "Request failed".
      clearAccessToken();
      if (typeof window !== "undefined") {
        window.location.href = "/login";
      }
      throw err;
    }

    return doFetch<T>(path, { ...options, _isRetry: true });
  }
}