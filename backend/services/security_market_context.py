"""
Security market context builder for LLM classification.

Looks up last price, par/call data, and estimated accrued dividend for all
preferred stocks / baby bonds linked to a set of parent (common stock) symbols
or directly-tagged preferred symbols.

The returned string is injected into LLM prompts so the model can make precise
price-move and trader-action recommendations — especially for redemption events
where the only correct analysis is arithmetic on known numbers, not guessing.

Usage:
    ctx = await get_market_context_for_symbols(
        tagged_symbols=article.tagged_symbols or [],
        session=session,
    )
    # ctx is e.g.:
    #   AFFECTED SECURITIES MARKET DATA:
    #   - FHNPRC (First Horizon Corp): last=$25.33 | par=$25.00 | ...
    #   ...
"""

from __future__ import annotations

import logging
from datetime import date
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models.security import Security
from models.price import Price
from models.dividend import Dividend

# Discount threshold: a preferred trading below this fraction of par is already
# pricing in significant distress — flag it so the LLM doesn't double-count.
_DISTRESS_DISCOUNT_PCT = 0.80  # below 80% of par = notable discount

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _normalize_fmp_symbol(sym: str) -> str:
    """
    Normalize FMP symbol format to our DB format.

    FMP sometimes returns preferred symbols with dashes (e.g. "FHN-PC"),
    but our securities table stores them without dashes ("FHNPRC").
    """
    return sym.strip().upper().replace("-", "")


def _calc_accrued_dividend(
    last_amount: float | None,
    last_ex_date: date | None,
    frequency: int | None,
    today: date | None = None,
) -> float | None:
    """
    Estimate the accrued dividend since the last ex-date.

    Returns None when inputs are missing.
    Caps at one full period's amount (handles ex-date in the future).
    """
    if not last_amount or not last_ex_date or not frequency or frequency <= 0:
        return None
    today = today or date.today()
    days_per_period = 365.0 / frequency
    days_since_ex = (today - last_ex_date).days
    if days_since_ex < 0:
        return 0.0
    ratio = min(days_since_ex / days_per_period, 1.0)
    return round(last_amount * ratio, 4)


@dataclass
class _SecData:
    symbol: str
    company_name: str
    par: float | None
    coupon: float | None
    annual_amount: float | None
    frequency: int | None
    call_date: date | None
    is_cumulative: bool
    last_price: float | None
    last_div_amount: float | None
    last_ex_date: date | None
    # EPS / earnings data from the securities table
    eps: float | None = None
    eps_estimated: float | None = None
    eps_surprise: float | None = None
    eps_report_date: date | None = None
    # 52-week range from prices table
    high_52w: float | None = None
    low_52w: float | None = None


def _format_security_line(s: _SecData) -> str:
    """Format one security's market data as a compact prompt line."""
    par = s.par or 25.0
    parts: list[str] = []

    if s.last_price is not None:
        parts.append(f"last=${s.last_price:.2f}")
        # Price-to-par ratio — signals if market is already pricing in distress
        pct_of_par = s.last_price / par * 100
        parts.append(f"({pct_of_par:.0f}% of par)")

    parts.append(f"par/call=${par:.2f}")

    if s.coupon is not None:
        parts.append(f"coupon={s.coupon:.2f}%")

    if s.annual_amount is not None:
        parts.append(f"annual_div=${s.annual_amount:.4f}")

    if s.call_date:
        parts.append(f"call_date={s.call_date.isoformat()}")

    if s.is_cumulative:
        parts.append("cumulative=yes")

    accrued = _calc_accrued_dividend(s.last_div_amount, s.last_ex_date, s.frequency)
    if accrued is not None:
        freq_label = {1: "annual", 2: "semi", 4: "quarterly", 12: "monthly"}.get(
            s.frequency or 0, f"freq={s.frequency}"
        )
        parts.append(
            f"est_accrued=${accrued:.4f} "
            f"(last_div=${s.last_div_amount:.4f} {freq_label}, "
            f"ex={s.last_ex_date.isoformat() if s.last_ex_date else 'n/a'})"
        )

    # 52-week range context
    if s.high_52w is not None and s.low_52w is not None and s.last_price is not None:
        parts.append(f"52w=${s.low_52w:.2f}-${s.high_52w:.2f}")

    # EPS / earnings context (helps with earnings coverage analysis)
    if s.eps is not None and s.eps_estimated is not None and s.eps_surprise is not None:
        surprise_sign = "+" if s.eps_surprise >= 0 else ""
        surprise_pct = (s.eps_surprise / abs(s.eps_estimated) * 100) if s.eps_estimated else 0
        parts.append(
            f"eps_actual=${s.eps:.4f} vs est=${s.eps_estimated:.4f} "
            f"(surprise={surprise_sign}{s.eps_surprise:.4f}, {surprise_sign}{surprise_pct:.0f}%"
            f"{', reported ' + s.eps_report_date.isoformat() if s.eps_report_date else ''})"
        )
    elif s.eps is not None:
        parts.append(f"eps=${s.eps:.4f}")

    # Distress flag — if trading far below par, market is already discounting
    if s.last_price is not None and s.last_price < par * _DISTRESS_DISCOUNT_PCT:
        discount_pct = (par - s.last_price) / par * 100
        parts.append(f"[DISTRESS: trading {discount_pct:.0f}% below par — market pricing in risk]")

    header = f"- {s.symbol} ({s.company_name})"
    return f"{header}: {' | '.join(parts)}" if parts else header


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_EVENT_BENCHMARKS = """\
PRICE IMPACT BENCHMARKS — apply the one matching this event type:

REDEMPTION / CALL AT PAR ($25 or stated par):
  Use ONLY the numbers above — do not guess.
  price_move_pct = (par - last_price) / last_price * 100
  total_return   = (par + est_accrued - last_price) / last_price * 100
  sell if total_return < -1.0% | buy if total_return > +0.5% | else hold
  NOTE: if stock is already AT par (+/-2%), move is ~0%; do not say -5-10%.

DIVIDEND SUSPENSION / OMISSION:
  Preferred stock typically drops -30% to -70% depending on context.
  Larger drop (-50% to -70%) when: trading at premium to par, high coupon, or no prior distress signal.
  Smaller drop (-20% to -35%) when: already deeply discounted [DISTRESS flag above], cumulative=yes, or near-junk issuer.
  If cumulative=yes: accumulated dividends remain legally owed, which slightly cushions the fall.
  trader_action: SELL (immediate income loss; exit before further decline).
  Use the last_price above as the baseline for the move, not par.

BANKRUPTCY / RECEIVERSHIP / DEFAULT:
  Preferred stock: typically -80% to -100% (equity subordinate to all debt).
  Baby bonds / ETDs (seniority=senior or subordinated notes): -40% to -80% depending on recovery estimate.
  Check seniority field — senior secured notes recover more than perpetual preferred.
  trader_action: SELL immediately — preferred has near-zero liquidation value in most bankruptcies.

CREDIT DOWNGRADE:
  IG to sub-IG (junk) downgrade: -8% to -20% on preferred price.
  Multiple-notch downgrade (2+ notches): -10% to -25%.
  Near-distress / CCC or below: -15% to -40%.
  Single-notch IG downgrade: -3% to -8%.
  Higher coupon = more yield cushion = smaller price move.
  If [DISTRESS] flag set, market has already priced some of this in — use lower end of range.

TENDER OFFER FOR PREFERRED OR DEBT:
  Price moves toward the stated tender price, not par.
  If tender_price < last_price: price will drop to tender price — SELL at market before deadline.
  If tender_price > last_price: arbitrage opportunity — BUY up to tender price.
  Partial tender: remaining non-tendered shares may stay near last_price or drop on thin liquidity.

GOING-PRIVATE MERGER / ACQUISITION:
  CRITICAL: Preferred stock treatment varies widely. You MUST identify which scenario applies from the filing text:

  SCENARIO A — Preferred redeemed/cashed out:
    Key language: "will be cancelled and converted to the right to receive $X", "will be redeemed for $X",
    "will receive $X per share in cash".
    price_move = (stated_consideration - last_price) / last_price * 100.
    If consideration = par ($25): use the REDEMPTION formula above.
    trader_action: BUY if current price is materially below consideration; SELL if above.

  SCENARIO B — Preferred remains outstanding as private company preferred:
    Key language: "will remain outstanding as a share of preferred stock of the Surviving Corporation",
    "will continue to be outstanding", "preferred units will remain outstanding".
    BEARISH for existing holders: loses exchange listing, becomes illiquid private preferred.
    Price typically drops -15% to -40% as a liquidity discount on private/unlisted preferred.
    Exception: if [DISTRESS] flag is already set, the security is already deeply discounted —
    incremental liquidity discount is smaller (-5% to -15%) since market already prices in risk.
    trader_action: SELL before deal closes — do not hold illiquid private preferred.

  IF PREFERRED TREATMENT IS NOT EXPLICITLY STATED IN THE AVAILABLE TEXT:
    Do NOT assume par redemption. Default to WATCH with a note that preferred treatment is unconfirmed.
    Say: "Preferred stock treatment not specified in available filing excerpt; verify full filing."
    trader_action: WATCH (not BUY).

EARNINGS RELEASE (8-K Item 2.02 / 10-K / 10-Q):
  Use eps_surprise data above when available:
    - Surprise > +20% vs estimate: slight positive for preferred (+1% to +3%); HOLD.
    - Surprise < -20% vs estimate: modest negative (-3% to -8%); WATCH.
    - Surprise < -50% vs estimate or net loss when profit expected: significant (-8% to -20%); WATCH/SELL.
  BDC / mREIT / closed-end fund: compare NII per share vs quarterly dividend amount.
    - NII > quarterly_div: dividend well-covered; HOLD.
    - NII < quarterly_div by 10-20%: coverage declining; WATCH.
    - NII < quarterly_div by >30%: imminent cut risk; consider SELL.
  REIT: FFO/AFFO vs preferred dividend coverage.
  Bank / insurance: focus on tier-1 capital, net interest margin changes.
  If no preferred-specific data: earnings calls alone rarely move preferred >2% either direction.

NEW ISSUANCE (424B5 / preferred or baby bond offering):
  Existing holders: slight dilution / marginal pressure (-0.5% to -2%).
  If new issue is at HIGHER coupon than existing series: negative signal (implies credit cost up) — (-1% to -4%).
  If new issue is at LOWER coupon: positive signal (credit improving) — (+0.5% to +1.5%).
  trader_action: HOLD for existing; new issue is generally good for capital structure.

CREDIT UPGRADE:
  Single notch: +2% to +5% on preferred price.
  Multiple notches or to IG: +4% to +10%.
  trader_action: HOLD (don't chase the pop; wait for confirmation).
"""


async def get_market_context_for_symbols(
    tagged_symbols: list[str],
    session: AsyncSession,
) -> str | None:
    """
    Build an LLM prompt context block for securities linked to the given symbols.

    ``tagged_symbols`` may include:
    - Common stock symbols (e.g. "FHN", "AGNC") — we find all linked preferreds
    - Direct preferred/baby bond symbols (e.g. "FHNPRC", "AGNCZ")
    - FMP-format preferred symbols with dashes (e.g. "FHN-PC") — normalized

    Returns a formatted string to inject into the LLM prompt, or None when:
    - No symbols provided
    - No matching securities found
    - No price data available for any match
    """
    if not tagged_symbols:
        return None

    # Normalize all input symbols
    normalized = list({_normalize_fmp_symbol(s) for s in tagged_symbols if s})
    if not normalized:
        return None

    # ── Query securities matching as preferred OR common parent ───────────────
    # We use raw SQL for the complex join with the latest dividend subquery
    stmt = text("""
        SELECT
            s.symbol,
            s.company_name,
            s.par,
            s.coupon,
            s.annual_amount,
            s.frequency,
            s.call_date,
            s.is_cumulative,
            s.eps,
            s.eps_estimated,
            s.eps_surprise,
            s.eps_report_date,
            p.last        AS last_price,
            p.high_52w,
            p.low_52w,
            d.amount      AS last_div_amount,
            d.ex_date     AS last_ex_date
        FROM securities s
        LEFT JOIN prices p ON p.security_id = s.id
        LEFT JOIN LATERAL (
            SELECT amount, ex_date
            FROM dividends
            WHERE security_id = s.id
              AND is_suspended = false
            ORDER BY ex_date DESC
            LIMIT 1
        ) d ON true
        WHERE s.is_active = true
          AND (
              s.symbol = ANY(:syms)
              OR s.common_stock_symbol = ANY(:syms)
          )
        ORDER BY s.symbol
    """)

    try:
        result = await session.execute(stmt, {"syms": normalized})
        rows = result.fetchall()
    except Exception as exc:
        logger.warning("get_market_context_for_symbols: DB error: %s", exc)
        return None

    if not rows:
        return None

    securities: list[_SecData] = []
    for row in rows:
        sec = _SecData(
            symbol=row.symbol,
            company_name=row.company_name,
            par=float(row.par) if row.par is not None else None,
            coupon=float(row.coupon) if row.coupon is not None else None,
            annual_amount=float(row.annual_amount) if row.annual_amount is not None else None,
            frequency=row.frequency,
            call_date=row.call_date,
            is_cumulative=bool(row.is_cumulative),
            last_price=float(row.last_price) if row.last_price is not None else None,
            last_div_amount=float(row.last_div_amount) if row.last_div_amount is not None else None,
            last_ex_date=row.last_ex_date,
            eps=float(row.eps) if row.eps is not None else None,
            eps_estimated=float(row.eps_estimated) if row.eps_estimated is not None else None,
            eps_surprise=float(row.eps_surprise) if row.eps_surprise is not None else None,
            eps_report_date=row.eps_report_date,
            high_52w=float(row.high_52w) if row.high_52w is not None else None,
            low_52w=float(row.low_52w) if row.low_52w is not None else None,
        )
        securities.append(sec)

    # Filter to securities that have at least a price or dividend — otherwise not useful
    useful = [s for s in securities if s.last_price is not None or s.last_div_amount is not None]
    if not useful:
        # Fall back to all securities if none have pricing data yet
        useful = securities

    if not useful:
        return None

    lines = ["AFFECTED SECURITIES MARKET DATA (use for precise price calculations):"]
    for sec in useful:
        lines.append(_format_security_line(sec))

    lines.append(_EVENT_BENCHMARKS)

    return "\n".join(lines)


async def get_market_context_for_single_symbol(
    symbol: str,
    session: AsyncSession,
) -> str | None:
    """
    Convenience wrapper for a single symbol (used by the SEC filing classifier job).
    """
    return await get_market_context_for_symbols([symbol], session=session)
