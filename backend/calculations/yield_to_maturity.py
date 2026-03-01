"""
Yield to Maturity (YTM) calculations.

Step 13.9: YTM Simple and YTM XIRR.
Reference: docs/FORMULAS.md Section 10.
"""

from datetime import date
from decimal import Decimal
from typing import Optional

from calculations.accumulated_dividend import parse_distribution_dates
from calculations.dividends_until_date import dividends_until_date
from calculations.xirr import CashFlow, xirr_percent


def years_until_maturity(
    maturity_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """Compute fractional years until maturity date on a 365.25 day basis."""
    if maturity_date is None:
        return None

    if as_of_date is None:
        as_of_date = date.today()

    days = (maturity_date - as_of_date).days
    if days <= 0:
        return None

    years = float(Decimal(str(days)) / Decimal("365.25"))
    return round(years, 6)


def ytm_simple(
    par: Optional[float],
    last_price: Optional[float],
    dividends_until_maturity: Optional[float],
    maturity_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """
    Compute simple Yield to Maturity (YTM).

    Formula:
      YTM Simple = ((Par - Last Price + Dividends Until Maturity) / Years Until Maturity) / Last Price
    """
    if par is None or last_price is None or maturity_date is None:
        return None
    if par <= 0 or last_price <= 0:
        return None

    years = years_until_maturity(maturity_date=maturity_date, as_of_date=as_of_date)
    if years is None or years <= 0:
        return None

    divs = (
        float(dividends_until_maturity)
        if dividends_until_maturity is not None
        else 0.0
    )
    numerator = float(Decimal(str(par)) - Decimal(str(last_price)) + Decimal(str(divs)))
    annualized = float(Decimal(str(numerator)) / Decimal(str(years)))
    ytm_ratio = float(Decimal(str(annualized)) / Decimal(str(last_price)))
    return round(ytm_ratio * 100, 4)


def build_ytm_cash_flows(
    last_price: Optional[float],
    par: Optional[float],
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    maturity_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> list[CashFlow]:
    """
    Build YTM cash flow series for XIRR.

    Cash flow construction:
      - Today (settlement): -Last Price
      - Each future payment date before maturity: +Per_Period_Dividend
      - Maturity date: +(Par + Final Dividend)
    """
    if as_of_date is None:
        as_of_date = date.today()

    if maturity_date is None or maturity_date <= as_of_date:
        return []
    if last_price is None or par is None or last_price <= 0 or par <= 0:
        return []

    cash_flows: list[CashFlow] = [(as_of_date, -float(last_price))]

    projected = dividends_until_date(
        distribution_dates=distribution_dates,
        per_period_dividend=per_period_dividend,
        target_date=maturity_date,
        start_date=as_of_date,
    )
    for pay_date, amount in projected:
        if pay_date < maturity_date:
            cash_flows.append((pay_date, float(amount)))

    final_dividend = _final_dividend_at_redemption(
        per_period_dividend=per_period_dividend,
        distribution_dates=distribution_dates,
        redemption_date=maturity_date,
    )
    cash_flows.append((maturity_date, float(par) + final_dividend))
    cash_flows.sort(key=lambda x: x[0])
    return cash_flows


def _final_dividend_at_redemption(
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    redemption_date: date,
) -> float:
    """
    Estimate final dividend included in maturity redemption cash flow.

    - Full period dividend when maturity date is an exact scheduled payment date.
    - Otherwise, pro-rated accrued dividend from prior scheduled payment date.
    """
    if per_period_dividend is None or per_period_dividend <= 0:
        return 0.0

    pairs = parse_distribution_dates(distribution_dates)
    if not pairs:
        return 0.0

    schedule: list[date] = []
    for y in (redemption_date.year - 1, redemption_date.year, redemption_date.year + 1):
        for m, d in pairs:
            try:
                schedule.append(date(y, m, d))
            except ValueError:
                continue
    schedule = sorted(set(schedule))

    if redemption_date in schedule:
        return float(per_period_dividend)

    prev_dt: Optional[date] = None
    next_dt: Optional[date] = None
    for dt in schedule:
        if dt < redemption_date:
            prev_dt = dt
        elif dt > redemption_date:
            next_dt = dt
            break

    if prev_dt is None or next_dt is None:
        return 0.0

    days_elapsed = (redemption_date - prev_dt).days
    days_in_period = (next_dt - prev_dt).days
    if days_elapsed <= 0 or days_in_period <= 0:
        return 0.0

    return float(
        Decimal(str(per_period_dividend))
        * Decimal(str(days_elapsed))
        / Decimal(str(days_in_period))
    )


def ytm_xirr(
    last_price: Optional[float],
    par: Optional[float],
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    maturity_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """Compute YTM using XIRR (percentage output)."""
    if maturity_date is None:
        return None
    if as_of_date is None:
        as_of_date = date.today()
    if maturity_date <= as_of_date:
        return None

    cash_flows = build_ytm_cash_flows(
        last_price=last_price,
        par=par,
        per_period_dividend=per_period_dividend,
        distribution_dates=distribution_dates,
        maturity_date=maturity_date,
        as_of_date=as_of_date,
    )
    if len(cash_flows) < 2:
        return None
    return xirr_percent(cash_flows)
