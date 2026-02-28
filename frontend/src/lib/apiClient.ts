const getBaseUrl = (): string =>
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Fetches JSON from the backend API. Use this instead of raw fetch().
 * @param path - API path (e.g. "/api/test"). Do not include the base URL.
 * @returns Parsed JSON response.
 * @throws On network error or non-2xx response.
 */
export async function apiGet<T>(path: string): Promise<T> {
  const baseUrl = getBaseUrl().replace(/\/$/, "");
  const url = path.startsWith("/") ? `${baseUrl}${path}` : `${baseUrl}/${path}`;
  const response = await fetch(url);

  if (!response.ok) {
    throw new Error(`API error: ${response.status} ${response.statusText}`);
  }

  return response.json() as Promise<T>;
}
