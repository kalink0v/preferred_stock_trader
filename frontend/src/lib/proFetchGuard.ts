export function hasAccessToken(accessToken?: string | null): boolean {
  return Boolean(accessToken && accessToken.trim().length > 0);
}

export function shouldFetchProData({
  isPro,
  accessToken,
}: {
  isPro: boolean;
  accessToken?: string | null;
}): boolean {
  return isPro && hasAccessToken(accessToken);
}
