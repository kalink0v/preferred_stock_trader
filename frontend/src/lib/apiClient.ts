const getBaseUrl = (): string =>
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type RequestOptions = {
  headers?: HeadersInit;
};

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
    throw new Error(`API error: ${response.status} ${response.statusText}`);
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
    throw new Error(`API error: ${response.status} ${response.statusText}`);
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
    throw new Error(`API error: ${response.status} ${response.statusText}`);
  }

  return response.json() as Promise<TResponse>;
}
