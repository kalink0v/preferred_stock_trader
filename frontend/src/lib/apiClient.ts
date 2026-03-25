const getBaseUrl = (): string =>
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type RequestOptions = {
  headers?: HeadersInit;
  /** When true, do not attempt refresh + retry on 401. */
  skipAuthRetry?: boolean;
};

function headersToRecord(headers: HeadersInit | undefined): Record<string, string> {
  if (!headers) {
    return {};
  }
  if (headers instanceof Headers) {
    const out: Record<string, string> = {};
    headers.forEach((value, key) => {
      out[key] = value;
    });
    return out;
  }
  if (Array.isArray(headers)) {
    return Object.fromEntries(headers);
  }
  return { ...headers };
}

function hasBearerAuthorization(headers: HeadersInit | undefined): boolean {
  const rec = headersToRecord(headers);
  const auth = rec.Authorization ?? rec.authorization;
  return typeof auth === "string" && auth.toLowerCase().startsWith("bearer ");
}

export function buildAuthHeaders(accessToken?: string, headers?: HeadersInit): HeadersInit | undefined {
  if (!accessToken) {
    return headers;
  }

  return {
    ...(headers ?? {}),
    Authorization: `Bearer ${accessToken}`,
  };
}

export function isAuthSessionExpiredError(err: unknown): boolean {
  return (
    err instanceof Error &&
    Object.prototype.hasOwnProperty.call(err, "authExpired") &&
    (err as { authExpired?: boolean }).authExpired === true
  );
}

function createAuthExpiredError(): Error {
  const err = new Error("Your session expired. Please sign in again.");
  Object.defineProperty(err, "authExpired", { value: true, enumerable: false });
  return err;
}

let refreshSingleFlight: Promise<{ accessToken: string; refreshToken: string } | null> | null =
  null;

async function refreshSessionTokensSingleFlight(): Promise<{
  accessToken: string;
  refreshToken: string;
} | null> {
  if (typeof window === "undefined") {
    return null;
  }
  if (!refreshSingleFlight) {
    refreshSingleFlight = (async () => {
      const { getCsrfToken, getSession } = await import("next-auth/react");
      const session = await getSession({ broadcast: false });
      const rt = session?.refreshToken;
      if (typeof rt !== "string" || !rt) {
        return null;
      }
      const baseUrl = getBaseUrl().replace(/\/$/, "");
      const res = await fetch(`${baseUrl}/api/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ refresh_token: rt }),
      });
      if (!res.ok) {
        return null;
      }
      const data = (await res.json()) as {
        access_token: string;
        refresh_token: string;
        expires_in: number;
      };
      const now = Math.floor(Date.now() / 1000);
      const csrfToken = await getCsrfToken();
      if (!csrfToken) {
        return null;
      }
      const sessionRes = await fetch("/api/auth/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          csrfToken,
          data: {
            accessToken: data.access_token,
            refreshToken: data.refresh_token,
            accessTokenExpires: now + data.expires_in,
          },
        }),
      });
      if (!sessionRes.ok) {
        return null;
      }
      await getSession({ broadcast: true });
      return {
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
      };
    })().finally(() => {
      refreshSingleFlight = null;
    });
  }
  return refreshSingleFlight;
}

function withBearer(headers: HeadersInit | undefined, accessToken: string): HeadersInit {
  return {
    ...headersToRecord(headers),
    Authorization: `Bearer ${accessToken}`,
  };
}

function cloneFormData(src: FormData): FormData {
  const next = new FormData();
  src.forEach((value, key) => {
    next.append(key, value);
  });
  return next;
}

async function fetchOnceWithAuthRetry(
  url: string,
  buildInit: (headers: HeadersInit | undefined) => RequestInit,
  options?: RequestOptions,
): Promise<Response> {
  const skip = options?.skipAuthRetry === true;
  const init = buildInit(options?.headers);
  const response = await fetch(url, init);

  if (
    skip ||
    response.ok ||
    response.status !== 401 ||
    !hasBearerAuthorization(init.headers)
  ) {
    return response;
  }

  const tokens = await refreshSessionTokensSingleFlight();
  if (!tokens) {
    throw createAuthExpiredError();
  }

  return fetch(url, buildInit(withBearer(options?.headers, tokens.accessToken)));
}

function mapStatusToFriendlyMessage(status: number): string {
  switch (status) {
    case 401:
      return "Please log in to continue.";
    case 403:
      return "You don't have permission to access this.";
    case 404:
      return "The requested data was not found.";
    case 429:
      return "Too many requests. Please wait a moment and try again.";
    case 500:
      return "Something went wrong on our end. Please try again.";
    case 502:
      return "The server is temporarily unavailable. Please try again.";
    case 503:
      return "The service is temporarily unavailable.";
    default:
      return "An unexpected error occurred. Please try again.";
  }
}

async function buildApiError(response: Response): Promise<Error> {
  const fallback = `API error: ${response.status} ${response.statusText}`;
  let rawDetail: string = fallback;

  try {
    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("application/json")) {
      const payload = (await response.json()) as { detail?: string };
      if (payload?.detail) {
        rawDetail = payload.detail;
      }
    } else {
      const text = (await response.text()).trim();
      if (text) {
        rawDetail = text;
      }
    }
  } catch {
    // Use fallback when body cannot be read.
  }

  console.error("[apiClient] API error:", response.status, response.statusText, rawDetail);

  const message = mapStatusToFriendlyMessage(response.status);
  const err = new Error(message);
  Object.defineProperty(err, "rawDetail", { value: rawDetail, enumerable: false });
  return err;
}

/**
 * Fetches JSON from the backend API. Use this instead of raw fetch().
 * @param path - API path (e.g. "/api/test"). Do not include the base URL.
 * @returns Parsed JSON response.
 * @throws On network error or non-2xx response.
 */
export async function apiGet<T>(path: string, options?: RequestOptions): Promise<T> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetchOnceWithAuthRetry(
    url,
    (headers) => ({ headers }),
    options,
  );

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<T>;
}

export async function apiPost<TResponse, TBody = unknown>(
  path: string,
  body?: TBody,
  options?: RequestOptions,
): Promise<TResponse> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const bodyStr = body !== undefined ? JSON.stringify(body) : undefined;
  const response = await fetchOnceWithAuthRetry(
    url,
    (headers) => ({
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(headers ?? {}),
      },
      body: bodyStr,
    }),
    options,
  );

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<TResponse>;
}

export async function apiPostForm<TResponse>(
  path: string,
  body: FormData,
  options?: RequestOptions,
): Promise<TResponse> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const skip = options?.skipAuthRetry === true;
  const headers = options?.headers;

  let response = await fetch(url, { method: "POST", headers, body });

  if (
    !skip &&
    response.status === 401 &&
    hasBearerAuthorization(headers)
  ) {
    const tokens = await refreshSessionTokensSingleFlight();
    if (!tokens) {
      throw createAuthExpiredError();
    }
    response = await fetch(url, {
      method: "POST",
      headers: withBearer(headers, tokens.accessToken),
      body: cloneFormData(body),
    });
  }

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<TResponse>;
}

export async function apiPut<TResponse, TBody>(
  path: string,
  body: TBody,
  options?: RequestOptions,
): Promise<TResponse> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const bodyStr = JSON.stringify(body);
  const response = await fetchOnceWithAuthRetry(
    url,
    (headers) => ({
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        ...(headers ?? {}),
      },
      body: bodyStr,
    }),
    options,
  );

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<TResponse>;
}

export async function apiDelete(
  path: string,
  options?: RequestOptions,
): Promise<void> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetchOnceWithAuthRetry(
    url,
    (headers) => ({
      method: "DELETE",
      headers,
    }),
    options,
  );

  if (!response.ok) {
    throw await buildApiError(response);
  }
}

export async function apiGetBlob(
  path: string,
  options?: RequestOptions,
): Promise<Blob> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetchOnceWithAuthRetry(
    url,
    (headers) => ({ headers }),
    options,
  );

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.blob();
}
