const getBaseUrl = (): string =>
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type RequestOptions = {
  headers?: HeadersInit;
};

export function buildAuthHeaders(accessToken?: string, headers?: HeadersInit): HeadersInit | undefined {
  if (!accessToken) {
    return headers;
  }

  return {
    ...(headers ?? {}),
    Authorization: `Bearer ${accessToken}`,
  };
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
  const response = await fetch(url, {
    headers: options?.headers,
  });

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<T>;
}

export async function apiPost<TResponse, TBody = unknown>(
  path: string,
  body?: TBody,
  options?: RequestOptions
): Promise<TResponse> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers ?? {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<TResponse>;
}

export async function apiPostForm<TResponse>(
  path: string,
  body: FormData,
  options?: RequestOptions
): Promise<TResponse> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetch(url, {
    method: "POST",
    headers: options?.headers,
    body,
  });

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<TResponse>;
}

export async function apiPut<TResponse, TBody>(
  path: string,
  body: TBody,
  options?: RequestOptions
): Promise<TResponse> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetch(url, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers ?? {}),
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.json() as Promise<TResponse>;
}

export async function apiDelete(
  path: string,
  options?: RequestOptions
): Promise<void> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetch(url, {
    method: "DELETE",
    headers: options?.headers,
  });

  if (!response.ok) {
    throw await buildApiError(response);
  }
}

export async function apiGetBlob(
  path: string,
  options?: RequestOptions
): Promise<Blob> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetch(url, {
    headers: options?.headers,
  });

  if (!response.ok) {
    throw await buildApiError(response);
  }

  return response.blob();
}
