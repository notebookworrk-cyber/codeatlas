/** Typed local API client. No external network. */

export type ApiError = {
  code: string;
  message: string;
  details?: Record<string, unknown>;
};

export class ApiRequestError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: Record<string, unknown>;

  constructor(status: number, body: ApiError) {
    super(body.message || `HTTP ${status}`);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = body.code;
    this.details = body.details ?? {};
  }
}

function apiBase(): string {
  return "";
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${apiBase()}${path}`;
  const response = await fetch(url, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const errorBody: ApiError =
      (parsed as { error?: ApiError } | null)?.error ?? {
        code: "http_error",
        message: `HTTP ${response.status}`,
      };
    throw new ApiRequestError(response.status, errorBody);
  }

  return parsed as T;
}

export function apiGet<T>(path: string): Promise<T> {
  return api<T>(path);
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return api<T>(path, { method: "POST", body: body === undefined ? null : JSON.stringify(body) });
}

export function apiPut<T>(path: string, body?: unknown): Promise<T> {
  return api<T>(path, { method: "PUT", body: body === undefined ? null : JSON.stringify(body) });
}

export function apiDelete<T>(path: string): Promise<T> {
  return api<T>(path, { method: "DELETE" });
}

export async function apiText(path: string): Promise<string> {
  const response = await fetch(`${apiBase()}${path}`);
  if (!response.ok) {
    throw new ApiRequestError(response.status, {
      code: "http_error",
      message: `HTTP ${response.status}`,
    });
  }
  return response.text();
}

export function downloadText(filename: string, content: string, mime: string): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}
