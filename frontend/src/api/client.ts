import type { Envelope } from "../types/api";

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").trim();

export const API_BASE_URL = rawBaseUrl.replace(/\/+$/, "");

const MOCK_OVERRIDE_KEY = "paalam.useMocks";

export function isMockModeEnabled(): boolean {
  try {
    const stored = localStorage.getItem(MOCK_OVERRIDE_KEY);
    if (stored === "true") return true;
    if (stored === "false") return false;
  } catch {
    // Ignore storage errors (e.g. private mode restrictions)
  }
  return (import.meta.env.VITE_USE_MOCKS ?? "").toLowerCase() === "true";
}

export function setMockModeOverride(enabled: boolean): void {
  try {
    localStorage.setItem(MOCK_OVERRIDE_KEY, enabled ? "true" : "false");
  } catch {
    // Ignore storage errors
  }
}

export type ApiErrorCode =
  | "NETWORK"
  | "BAD_REQUEST"
  | "CONFLICT"
  | "PAYLOAD_TOO_LARGE"
  | "UNSUPPORTED_MEDIA"
  | "VALIDATION"
  | "AI_UNAVAILABLE"
  | "NOT_CONFIGURED"
  | "SERVER_ERROR"
  | "UNKNOWN";

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;

  constructor(message: string, status: number, code: ApiErrorCode) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function statusToCode(status: number): ApiErrorCode {
  if (status === 400) return "BAD_REQUEST";
  if (status === 409) return "CONFLICT";
  if (status === 413) return "PAYLOAD_TOO_LARGE";
  if (status === 415) return "UNSUPPORTED_MEDIA";
  if (status === 422) return "VALIDATION";
  if (status === 502) return "AI_UNAVAILABLE";
  if (status === 503) return "NOT_CONFIGURED";
  if (status >= 500) return "SERVER_ERROR";
  return "UNKNOWN";
}

function friendlyMessageForStatus(status: number, fallback: string): string {
  if (status === 503) {
    return fallback || "The AI service is not configured on the server (missing GEMINI_API_KEY).";
  }
  if (status === 502) {
    return fallback || "The AI service returned an error or was busy. Please try again.";
  }
  if (status === 415) {
    return fallback || "Unsupported audio format. Record or upload WAV, MP3, AAC, OGG, FLAC, or AIFF.";
  }
  if (status === 413) {
    return fallback || "The uploaded file or audio exceeds the server size limit.";
  }
  if (status === 409) {
    return fallback || "This action conflicts with the current chapter state.";
  }
  return fallback || `Request failed (HTTP ${status}).`;
}

function buildUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: BodyInit | object | null;
  timeoutMs?: number;
}

/**
 * Low-level typed request helper that always expects and unwraps the shared
 * `{ success, data, error }` Envelope returned by every Paalam backend route.
 */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers: customHeaders, timeoutMs = 60_000, ...rest } = options;
  const headers = new Headers(customHeaders);

  let serializedBody: BodyInit | undefined;
  if (body instanceof FormData || body instanceof Blob || body instanceof ArrayBuffer || typeof body === "string") {
    serializedBody = body;
  } else if (body !== undefined && body !== null) {
    if (!headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    serializedBody = JSON.stringify(body);
  }

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  let response: Response;
  try {
    response = await fetch(buildUrl(path), {
      ...rest,
      headers,
      body: serializedBody,
      signal: rest.signal ?? controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("The request timed out. Please try again.", 0, "NETWORK");
    }
    throw new ApiError(
      "Could not reach the Paalam backend. Check that FastAPI is running and CORS allows this origin.",
      0,
      "NETWORK",
    );
  } finally {
    window.clearTimeout(timer);
  }

  let envelope: Envelope<T> | null = null;
  try {
    envelope = (await response.json()) as Envelope<T>;
  } catch {
    envelope = null;
  }

  if (!response.ok || !envelope || envelope.success !== true || envelope.data === null) {
    const serverMsg = envelope?.error ?? "";
    throw new ApiError(
      friendlyMessageForStatus(response.status, serverMsg),
      response.status,
      statusToCode(response.status),
    );
  }

  return envelope.data;
}

export async function mockEnvelopeDelay<T>(data: T, ms = 380): Promise<T> {
  await new Promise((resolve) => window.setTimeout(resolve, ms));
  const envelope: Envelope<T> = { success: true, data, error: null };
  if (!envelope.success || envelope.data === null) {
    throw new ApiError(envelope.error ?? "Mock error", 500, "SERVER_ERROR");
  }
  return envelope.data;
}
