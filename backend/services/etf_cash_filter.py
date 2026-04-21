"""Detect cash-equivalent rows in etf_holdings (unmatched money-market / deposit / treasury bill positions)."""

from __future__ import annotations

# Known cash / money-market tickers seen in preferred-stock ETFs.
# All-caps; we compare case-insensitively.
KNOWN_CASH_TICKERS: frozenset[str] = frozenset({
    "USD", "XTSLA", "AGPXX", "FGXXX", "TFDXX", "GVMXX", "IVMXX",
    "FEDXX", "MVRXX", "TMCXX", "BIL", "SGOV",
    "CASH",
})

# Substrings that, if present in raw_name for an unmatched row, mark it as cash.
CASH_NAME_SUBSTRINGS: tuple[str, ...] = (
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
)


def is_cash_equivalent(
    *,
    security_id: int | None,
    raw_ticker: str | None,
    raw_name: str | None,
) -> bool:
    """A row is cash if it's unmatched AND the ticker/name indicates cash/money market.

    Matched rows (security_id IS NOT NULL) are real preferreds and never cash.
    """
    if security_id is not None:
        return False
    if raw_ticker and raw_ticker.strip().upper() in KNOWN_CASH_TICKERS:
        return True
    if raw_name:
        upper_name = raw_name.upper()
        return any(sub in upper_name for sub in CASH_NAME_SUBSTRINGS)
    return False
