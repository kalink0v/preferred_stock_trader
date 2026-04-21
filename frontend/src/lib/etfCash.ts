/** Client-side cash-equivalent hints (backend is authoritative for filtering). */

export const KNOWN_CASH_TICKERS = new Set([
  "USD",
  "XTSLA",
  "AGPXX",
  "FGXXX",
  "TFDXX",
  "GVMXX",
  "IVMXX",
  "FEDXX",
  "MVRXX",
  "TMCXX",
  "BIL",
  "SGOV",
  "CASH",
]);

const CASH_NAME_SUBSTRINGS = [
  "MONEY MARKET",
  "MONEY MKT",
  "TREASURY BILL",
  "U.S. DOLLAR",
  "US DOLLAR",
  "USD CASH",
  "CASH COLLATERAL",
  "DEPOSIT",
  "OVERNIGHT",
  "REPO",
  "GOVT FUND",
  "GOVERNMENT FUND",
  "LIQUIDITY FUND",
];

export function isCashTicker(symbol: string): boolean {
  const s = symbol.trim().toUpperCase();
  return KNOWN_CASH_TICKERS.has(s);
}

/** Heuristic for compare rows where we only have symbol + company name (no security id). */
export function isCashLikeRow(symbol: string, companyName: string | null | undefined): boolean {
  if (isCashTicker(symbol)) return true;
  if (!companyName) return false;
  const u = companyName.toUpperCase();
  return CASH_NAME_SUBSTRINGS.some((sub) => u.includes(sub));
}
