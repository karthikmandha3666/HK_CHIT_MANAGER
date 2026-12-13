import { ENV } from "../config/env";

const REQUEST_TIMEOUT_MS = 45_000;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function isValidNonLocalStagingUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.toLowerCase();
    return (
      parsed.protocol === "https:" &&
      host !== "localhost" &&
      host !== "127.0.0.1" &&
      host !== "0.0.0.0"
    );
  } catch {
    return false;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  token?: string | null;
  companyId?: string | null;
}

function _notifyIfSessionExpired(status: number, hasToken: boolean): void {
  if (status === 401 && hasToken && typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("hk-auth-expired"));
  }
}

async function _safeFetch(url: string, init: RequestInit): Promise<Response> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(
        0,
        "TIMEOUT_ERROR",
        "Request timed out. If the staging server was sleeping, please try again.",
      );
    }
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      "Unable to reach the server. Check your internet connection and retry.",
    );
  } finally {
    clearTimeout(timeoutId);
  }
}

async function _handleJsonResponse<T>(
  response: Response,
  hasToken: boolean,
): Promise<T> {
  _notifyIfSessionExpired(response.status, hasToken);

  if (response.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? (data as { detail?: unknown }).detail
        : null;

    if (detail && typeof detail === "object") {
      const code = String((detail as { code?: unknown }).code ?? "HTTP_ERROR");
      const message = String(
        (detail as { message?: unknown }).message ?? response.statusText,
      );
      throw new ApiError(response.status, code, message);
    }
    throw new ApiError(
      response.status,
      "HTTP_ERROR",
      typeof detail === "string"
        ? detail
        : response.statusText || "Request failed",
    );
  }

  return data as T;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (options.token) {
    headers["Authorization"] = `Bearer ${options.token}`;
  }
  if (options.companyId) {
    headers["X-Company-ID"] = options.companyId;
  }

  const response = await _safeFetch(`${ENV.API_BASE_URL}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  return _handleJsonResponse<T>(response, Boolean(options.token));
}

export async function apiFormRequest<T>(
  path: string,
  formData: FormData,
  options: {
    token?: string | null;
    companyId?: string | null;
    method?: "POST" | "PUT";
  } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.token) {
    headers["Authorization"] = `Bearer ${options.token}`;
  }
  if (options.companyId) {
    headers["X-Company-ID"] = options.companyId;
  }

  const response = await _safeFetch(`${ENV.API_BASE_URL}${path}`, {
    method: options.method ?? "POST",
    headers,
    body: formData,
  });

  return _handleJsonResponse<T>(response, Boolean(options.token));
}

export async function fetchAuthorizedBlob(
  downloadPath: string,
  options: { token: string; companyId: string },
): Promise<Blob> {
  const normalized = downloadPath.startsWith("/api/v1")
    ? downloadPath.slice("/api/v1".length)
    : downloadPath;
  const response = await _safeFetch(`${ENV.API_BASE_URL}${normalized}`, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${options.token}`,
      "X-Company-ID": options.companyId,
    },
  });
  _notifyIfSessionExpired(response.status, true);
  if (!response.ok) {
    throw new ApiError(
      response.status,
      "DOWNLOAD_FAILED",
      `Unable to download file (${response.status}).`,
    );
  }
  return response.blob();
}

export async function fetchPrivateProofBlob(
  downloadPath: string,
  options: { token: string; companyId: string },
): Promise<Blob> {
  return fetchAuthorizedBlob(downloadPath, options);
}
