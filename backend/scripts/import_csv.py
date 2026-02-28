r"""
CSV import script for Screener_fullDB_filled_with_data_24.02.2026.csv (Steps 9.1–9.4).

Reads the CSV, parses and maps to securities, prices, dividends tables.
Run from backend directory: python scripts/import_csv.py [--path PATH] [--dry-run]

Usage:
  python scripts/import_csv.py              # Full import to DB
  python scripts/import_csv.py --dry-run     # Parse only, no DB write
  python scripts/import_csv.py --path C:\data\screener.csv
"""

import argparse
import asyncio
import csv
import re
import sys
from datetime import date, datetime
from pathlib import Path

# Add backend to path so imports work when run as script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from database import async_session_maker
from models.credit_rating import CreditRating
from models.dividend import Dividend
from models.etf_holding import EtfHolding
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.security import Security

# 14 ETFs per DATA_DICTIONARY (Step 9.7)
ETF_SYMBOLS = [
    "PFF", "PGX", "FPE", "PGF", "VRP", "PSK", "PFXF", "PFFD",
    "EPRF", "PFFA", "PFFV", "PFFR", "SPFF", "PFLD",
]

# Default CSV path relative to project root (parent of backend/)
DEFAULT_CSV_FILENAME = "Screener_fullDB_filled_with_data_24.02.2026.csv"
DEFAULT_CSV_REL_PATH = f"Sentian/Screener/{DEFAULT_CSV_FILENAME}"


def get_default_csv_path() -> Path:
    """Resolve default CSV path: project_root/Sentian/Screener/Screener_fullDB_filled_with_data_24.02.2026.csv."""
    # Script lives at backend/scripts/import_csv.py -> backend/ is parent of scripts/
    backend_dir = Path(__file__).resolve().parent.parent
    project_root = backend_dir.parent
    return project_root / "Sentian" / "Screener" / DEFAULT_CSV_FILENAME


# CSV column name -> securities table column (Step 9.2)
# Per DATA_DICTIONARY.md. "Is Tax Deductable" has typo in CSV.
CSV_TO_SECURITIES: dict[str, str] = {
    "Symbol": "symbol",
    "Company Name": "company_name",
    "CIK": "cik",
    "Common Stock": "common_stock_symbol",
    "CUSIP": "cusip",
    "SEDOL": "sedol",
    "FIGI": "figi",
    "Sector": "sector",
    "SIC Classification": "sic_classification",
    "GICS Industry": "gics_industry",
    "Annual Amount": "annual_amount",
    "Par": "par",
    "Coupon": "coupon",
    "Is Tax Deductable": "is_tax_deductible",
    "Seniority": "seniority",
    "IPO": "ipo_date",
    "Security Type": "security_type",
    "FI Type": "fi_type",
    "Issue": "issue_size",
    "Market Cap": "market_cap",
    "Exchange": "exchange",
    "Suspended": "is_suspended",
    "Cumulative": "is_cumulative",
    "Distribution Dates": "distribution_dates",
    "Frequency": "frequency",
    "Call Date": "call_date",
    "Maturity Date": "maturity_date",
    "EPS Report Date": "eps_report_date",
    "EPS": "eps",
    "EPS Estimated": "eps_estimated",
    "EPS Surprise": "eps_surprise",
    "EPS Fiscal Period": "eps_fiscal_period",
    "Next Report Date": "next_report_date",
    "Next Estimatee": "next_eps_estimated",
    "Next Fiscal Period": "next_fiscal_period",
}

# CSV column name -> prices table column (Step 9.3)
CSV_TO_PRICES: dict[str, str] = {
    "Last": "last",
    "Net": "net_change",
    "Change": "change_pct",
    "Volume": "volume",
    "Close": "close",
    "Avg Vol": "avg_volume_10d",
}

# CSV column name -> dividends table column (Step 9.4)
CSV_TO_DIVIDENDS: dict[str, str] = {
    "Ex-Dividend": "ex_date",
    "Dividend": "amount",
    "Ex-Dividend declared date": "declared_date",
    "Frequency": "frequency",
}

# CSV column name -> floating_rate_params table column (Step 9.5)
# Only populated when Benchmark or FI Type indicates floating-rate security.
CSV_TO_FLOATING_RATE: dict[str, str] = {
    "Benchmark": "benchmark_type",
    "Benchmark Rate": "benchmark_rate",
    "Fixed Rate": "fixed_rate",
    "Fixed Spread": "fixed_spread",
    "Min Rate": "min_rate",
    "Max Rate": "max_rate",
    "ARRC": "arrc_value",
    "Pro Rata": "is_pro_rata",
}

# CSV column name -> credit_ratings table column (Step 9.6)
CSV_TO_CREDIT_RATINGS: dict[str, str] = {
    "S&P": "sp_rating",
    "Moody's": "moodys_rating",
    "Fitch": "fitch_rating",
    "S&P Dated": "sp_date",
    "S&P Outlook": "sp_outlook",
    "Moody's Dated": "moodys_date",
    "Moody's Outlook": "moodys_outlook",
    "Fitch Dated": "fitch_date",
    "Fitch Outlook": "fitch_outlook",
}


def _parse_date(s: str) -> datetime | None:
    """Parse JS-style date like 'Tue May 25 2021 07:00:00 GMT+0300 (...)' to date."""
    if not s or not s.strip():
        return None
    s = s.strip()
    # Match "Tue May 25 2021 07:00:00" (before GMT)
    m = re.match(r"(\w{3} \w{3} \d{1,2} \d{4} \d{2}:\d{2}:\d{2})", s)
    if m:
        try:
            dt = datetime.strptime(m.group(1), "%a %b %d %Y %H:%M:%S")
            return dt
        except ValueError:
            pass
    return None


def _parse_bool(s: str) -> bool:
    """Parse 'true'/'false' string to bool."""
    if not s or not s.strip():
        return False
    return s.strip().lower() in ("true", "1", "yes", "y")


def _parse_float(s: str) -> float | None:
    """Parse string to float. Returns None if empty or invalid."""
    if not s or not s.strip():
        return None
    try:
        return float(s.strip().replace(",", ""))
    except ValueError:
        return None


def _parse_int(s: str) -> int | None:
    """Parse string to int. Returns None if empty or invalid."""
    if not s or not s.strip():
        return None
    try:
        return int(float(s.strip().replace(",", "")))
    except (ValueError, TypeError):
        return None


def _parse_str(s: str, max_len: int | None = None) -> str | None:
    """Parse string, strip whitespace. None if empty."""
    if not s or not s.strip():
        return None
    s = s.strip()
    if max_len and len(s) > max_len:
        s = s[:max_len]
    return s


def parse_security_row(row: dict[str, str]) -> dict:
    """
    Map CSV row to securities table columns. Returns dict with DB column names.
    """
    result: dict = {}
    for csv_col, db_col in CSV_TO_SECURITIES.items():
        raw = row.get(csv_col, "")
        if not raw or not str(raw).strip():
            if db_col in ("symbol", "company_name"):
                result[db_col] = "" if db_col == "company_name" else "UNKNOWN"
            continue

        val: str | None | float | int | bool | datetime = None
        if db_col in ("symbol", "company_name", "cik", "common_stock_symbol",
                      "cusip", "sedol", "figi", "sector", "sic_classification",
                      "gics_industry", "seniority", "security_type", "fi_type",
                      "exchange", "distribution_dates", "eps_fiscal_period",
                      "next_fiscal_period"):
            max_len = {
                "symbol": 20, "cik": 20, "common_stock_symbol": 10,
                "cusip": 9, "sedol": 7, "figi": 12,
                "sector": 50, "sic_classification": 100, "gics_industry": 100,
                "seniority": 50, "security_type": 50, "fi_type": 50,
                "exchange": 10, "distribution_dates": 200,
                "eps_fiscal_period": 20, "next_fiscal_period": 20,
            }.get(db_col)
            val = _parse_str(raw, max_len=max_len)
            if val is None and db_col in ("symbol", "company_name"):
                val = "" if db_col == "company_name" else "UNKNOWN"
        elif db_col in ("annual_amount", "par", "coupon", "market_cap",
                        "eps", "eps_estimated", "eps_surprise", "next_eps_estimated"):
            val = _parse_float(raw)
        elif db_col == "issue_size":
            val = _parse_int(raw)
        elif db_col in ("is_tax_deductible", "is_suspended", "is_cumulative"):
            val = _parse_bool(raw)
        elif db_col in ("ipo_date", "call_date", "maturity_date",
                        "eps_report_date", "next_report_date"):
            dt = _parse_date(raw)
            val = dt.date() if dt else None
        elif db_col == "frequency":
            val = _parse_int(raw)

        if val is not None:
            result[db_col] = val

    # Ensure required fields
    if "symbol" not in result or not result["symbol"]:
        return {}
    if "company_name" not in result or not result["company_name"]:
        result["company_name"] = result["symbol"]

    return result


def parse_price_row(row: dict[str, str]) -> dict:
    """
    Map CSV row to prices table columns. Returns dict with DB column names.
    Excludes security_id (added during import).
    """
    result: dict = {}
    for csv_col, db_col in CSV_TO_PRICES.items():
        raw = row.get(csv_col, "")
        if not raw or not str(raw).strip():
            continue
        if db_col == "volume":
            val = _parse_int(raw)
        else:
            val = _parse_float(raw)
        if val is not None:
            result[db_col] = val
    return result


def parse_dividend_row(row: dict[str, str]) -> dict | None:
    """
    Map CSV row to dividends table columns. Returns dict or None if ex_date missing.
    Excludes security_id (added during import).
    """
    ex_date_raw = row.get("Ex-Dividend", "").strip()
    if not ex_date_raw:
        return None

    dt = _parse_date(ex_date_raw)
    if not dt:
        return None

    result: dict = {"ex_date": dt.date(), "source": "csv_import"}

    for csv_col, db_col in CSV_TO_DIVIDENDS.items():
        if db_col == "ex_date":
            continue
        raw = row.get(csv_col, "")
        if not raw or not str(raw).strip():
            continue
        if db_col == "frequency":
            val = _parse_int(raw)
        elif db_col == "amount":
            val = _parse_float(raw)
        elif db_col == "declared_date":
            d = _parse_date(raw)
            val = d.date() if d else None
        else:
            continue
        if val is not None:
            result[db_col] = val

    return result


def parse_floating_rate_row(row: dict[str, str]) -> dict | None:
    """
    Map CSV row to floating_rate_params columns. Returns None if no Benchmark (not a floater).
    Only applicable for Fixed-to-Float and Floating securities.
    """
    benchmark = row.get("Benchmark", "").strip()
    if not benchmark:
        return None

    result: dict = {"benchmark_type": _parse_str(benchmark, max_len=20)}
    if not result["benchmark_type"]:
        return None

    for csv_col, db_col in CSV_TO_FLOATING_RATE.items():
        if db_col == "benchmark_type":
            continue
        raw = row.get(csv_col, "")
        if not raw or not str(raw).strip():
            continue
        if db_col == "is_pro_rata":
            val = _parse_bool(raw)
        else:
            val = _parse_float(raw)
        if val is not None:
            result[db_col] = val

    return result


def parse_credit_rating_row(row: dict[str, str]) -> dict | None:
    """
    Map CSV row to credit_ratings columns. Returns None if no rating data.
    Only insert when at least one of S&P, Moody's, Fitch has a value.
    """
    result: dict = {}
    for csv_col, db_col in CSV_TO_CREDIT_RATINGS.items():
        raw = row.get(csv_col, "")
        if not raw or not str(raw).strip():
            continue
        if db_col in ("sp_date", "moodys_date", "fitch_date"):
            dt = _parse_date(raw)
            val = dt.date() if dt else None
        else:
            val = _parse_str(raw, max_len=20 if "outlook" in db_col else 10)
        if val is not None:
            result[db_col] = val

    # Only return if we have at least one rating
    if any(k in result for k in ("sp_rating", "moodys_rating", "fitch_rating")):
        return result
    return None


def parse_etf_holding_for_symbol(
    row: dict[str, str], etf: str
) -> dict | None:
    """
    Extract ETF holding data for one ETF from a CSV row.
    Returns dict with shares, weight_pct, market_value (delta_10d skipped - CSV has [object Object]).
    Returns None if no data for this ETF.
    """
    shares_raw = row.get(etf, "")
    weight_raw = row.get(f"{etf} %", "")
    mv_raw = row.get(f"{etf} MV", "")
    delta_raw = row.get(f"{etf} Delta", "")

    shares = _parse_int(shares_raw)
    weight_pct = _parse_float(weight_raw)
    market_value = _parse_float(mv_raw)
    # Skip delta - CSV contains [object Object], not usable per DATA_DICTIONARY
    delta_val = _parse_float(delta_raw) if delta_raw and "[object Object]" not in str(delta_raw) else None

    if shares is None and weight_pct is None and market_value is None:
        return None

    result: dict = {"source": "csv_import"}
    if shares is not None:
        result["shares"] = shares
    if weight_pct is not None:
        result["weight_pct"] = weight_pct
    if market_value is not None:
        result["market_value"] = market_value
    if delta_val is not None:
        result["delta_10d"] = delta_val

    return result


def read_csv(csv_path: Path) -> list[dict[str, str]]:
    """
    Read the CSV file and return a list of row dicts (keys = column names).

    The CSV has two header rows: first is group headers (Price, CY, YTC, etc.),
    second is actual column names (Symbol, Last, Net, etc.). We skip the first
    and use the second as DictReader fieldnames.
    Handles UTF-8 with optional BOM.
    """
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    rows: list[dict[str, str]] = []
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        next(f)  # Skip first row (group headers)
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(dict(row))

    return rows


async def import_securities(rows: list[dict[str, str]]) -> tuple[int, int]:
    """
    Parse CSV rows and upsert into securities table.
    Returns (inserted_count, updated_count).
    """
    inserted = 0
    updated = 0
    skipped = 0

    async with async_session_maker() as session:
        for row in rows:
            data = parse_security_row(row)
            if not data or not data.get("symbol"):
                skipped += 1
                continue

            result = await session.execute(
                select(Security).where(Security.symbol == data["symbol"])
            )
            existing = result.scalar_one_or_none()

            if existing:
                for k, v in data.items():
                    if k != "symbol":
                        setattr(existing, k, v)
                updated += 1
            else:
                security = Security(**data)
                session.add(security)
                inserted += 1

        await session.commit()

    return inserted, updated


async def import_prices(rows: list[dict[str, str]]) -> tuple[int, int]:
    """
    Parse CSV price columns and upsert into prices table.
    Returns (inserted_count, updated_count).
    """
    inserted = 0
    updated = 0

    async with async_session_maker() as session:
        # Build symbol -> security_id map
        result = await session.execute(select(Security.id, Security.symbol))
        symbol_to_id = {row.symbol: row.id for row in result.all()}

        for row in rows:
            symbol = row.get("Symbol", "").strip()
            if not symbol or symbol not in symbol_to_id:
                continue

            data = parse_price_row(row)
            if not data:
                continue

            security_id = symbol_to_id[symbol]
            data["security_id"] = security_id

            # Check if price row exists for this security
            price_result = await session.execute(
                select(Price).where(Price.security_id == security_id)
            )
            existing = price_result.scalar_one_or_none()

            if existing:
                for k, v in data.items():
                    if k != "security_id":
                        setattr(existing, k, v)
                updated += 1
            else:
                price = Price(**data)
                session.add(price)
                inserted += 1

        await session.commit()

    return inserted, updated


async def import_dividends(rows: list[dict[str, str]]) -> tuple[int, int]:
    """
    Parse CSV dividend columns and upsert into dividends table.
    One dividend per security (next ex-dividend from CSV). Upserts by (security_id, ex_date).
    Returns (inserted_count, updated_count).
    """
    inserted = 0
    updated = 0

    async with async_session_maker() as session:
        result = await session.execute(select(Security.id, Security.symbol))
        symbol_to_id = {row.symbol: row.id for row in result.all()}

        for row in rows:
            symbol = row.get("Symbol", "").strip()
            if not symbol or symbol not in symbol_to_id:
                continue

            data = parse_dividend_row(row)
            if not data:
                continue

            security_id = symbol_to_id[symbol]
            data["security_id"] = security_id

            # Check if dividend exists for (security_id, ex_date)
            div_result = await session.execute(
                select(Dividend).where(
                    Dividend.security_id == security_id,
                    Dividend.ex_date == data["ex_date"],
                )
            )
            existing = div_result.scalar_one_or_none()

            if existing:
                for k, v in data.items():
                    if k not in ("security_id", "ex_date"):
                        setattr(existing, k, v)
                updated += 1
            else:
                div = Dividend(**data)
                session.add(div)
                inserted += 1

        await session.commit()

    return inserted, updated


async def import_floating_rate_params(rows: list[dict[str, str]]) -> tuple[int, int]:
    """
    Parse CSV floating rate columns and upsert into floating_rate_params table.
    Only for securities with Benchmark populated (floating-rate). One row per security.
    Returns (inserted_count, updated_count).
    """
    inserted = 0
    updated = 0

    async with async_session_maker() as session:
        result = await session.execute(select(Security.id, Security.symbol))
        symbol_to_id = {row.symbol: row.id for row in result.all()}

        for row in rows:
            symbol = row.get("Symbol", "").strip()
            if not symbol or symbol not in symbol_to_id:
                continue

            data = parse_floating_rate_row(row)
            if not data:
                continue

            security_id = symbol_to_id[symbol]
            data["security_id"] = security_id

            frp_result = await session.execute(
                select(FloatingRateParam).where(FloatingRateParam.security_id == security_id)
            )
            existing = frp_result.scalar_one_or_none()

            if existing:
                for k, v in data.items():
                    if k != "security_id":
                        setattr(existing, k, v)
                updated += 1
            else:
                frp = FloatingRateParam(**data)
                session.add(frp)
                inserted += 1

        await session.commit()

    return inserted, updated


async def import_credit_ratings(rows: list[dict[str, str]]) -> tuple[int, int]:
    """
    Parse CSV credit rating columns and upsert into credit_ratings table.
    One row per security. Only for securities with at least one rating (S&P, Moody's, Fitch).
    Returns (inserted_count, updated_count).
    """
    inserted = 0
    updated = 0

    async with async_session_maker() as session:
        result = await session.execute(select(Security.id, Security.symbol))
        symbol_to_id = {row.symbol: row.id for row in result.all()}

        for row in rows:
            symbol = row.get("Symbol", "").strip()
            if not symbol or symbol not in symbol_to_id:
                continue

            data = parse_credit_rating_row(row)
            if not data:
                continue

            security_id = symbol_to_id[symbol]
            data["security_id"] = security_id

            cr_result = await session.execute(
                select(CreditRating).where(CreditRating.security_id == security_id)
            )
            existing = cr_result.scalar_one_or_none()

            if existing:
                for k, v in data.items():
                    if k != "security_id":
                        setattr(existing, k, v)
                updated += 1
            else:
                cr = CreditRating(**data)
                session.add(cr)
                inserted += 1

        await session.commit()

    return inserted, updated


async def import_etf_holdings(
    rows: list[dict[str, str]], snapshot_date: date
) -> tuple[int, int]:
    """
    Parse CSV ETF holdings columns and upsert into etf_holdings table.
    One row per (etf_symbol, security_id, snapshot_date). Skips delta (CSV has [object Object]).
    Returns (inserted_count, updated_count).
    """
    inserted = 0
    updated = 0

    async with async_session_maker() as session:
        result = await session.execute(select(Security.id, Security.symbol))
        symbol_to_id = {row.symbol: row.id for row in result.all()}

        for row in rows:
            symbol = row.get("Symbol", "").strip()
            if not symbol or symbol not in symbol_to_id:
                continue

            security_id = symbol_to_id[symbol]

            for etf in ETF_SYMBOLS:
                data = parse_etf_holding_for_symbol(row, etf)
                if not data:
                    continue

                data["etf_symbol"] = etf
                data["security_id"] = security_id
                data["snapshot_date"] = snapshot_date

                eh_result = await session.execute(
                    select(EtfHolding).where(
                        EtfHolding.etf_symbol == etf,
                        EtfHolding.security_id == security_id,
                        EtfHolding.snapshot_date == snapshot_date,
                    )
                )
                existing = eh_result.scalar_one_or_none()

                if existing:
                    for k, v in data.items():
                        if k not in ("etf_symbol", "security_id", "snapshot_date"):
                            setattr(existing, k, v)
                    updated += 1
                else:
                    eh = EtfHolding(**data)
                    session.add(eh)
                    inserted += 1

        await session.commit()

    return inserted, updated


def main() -> int:
    """Read CSV, optionally import to DB. Returns 0 on success, 1 on error."""
    parser = argparse.ArgumentParser(
        description="Import Screener CSV to database (Steps 9.1–9.2)."
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=None,
        help=f"Path to CSV file. Default: {{project_root}}/{DEFAULT_CSV_REL_PATH}",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse only, do not write to database.",
    )
    parser.add_argument(
        "--snapshot-date",
        type=str,
        default=None,
        help="Date for ETF holdings snapshot (YYYY-MM-DD). Default: today.",
    )
    args = parser.parse_args()

    snapshot_date: date
    if args.snapshot_date:
        try:
            snapshot_date = datetime.strptime(args.snapshot_date, "%Y-%m-%d").date()
        except ValueError:
            print(f"ERROR: Invalid --snapshot-date '{args.snapshot_date}'. Use YYYY-MM-DD.")
            return 1
    else:
        snapshot_date = date.today()

    csv_path = args.path if args.path is not None else get_default_csv_path()

    print(f"Reading CSV: {csv_path}")
    print("-" * 60)

    try:
        rows = read_csv(csv_path)
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        print("\nPlace the CSV file at:")
        print(f"  {get_default_csv_path()}")
        print("\nOr pass a custom path: python scripts/import_csv.py --path /path/to/file.csv")
        return 1

    if not rows:
        print("WARNING: CSV is empty or has no data rows.")
        return 0

    columns = list(rows[0].keys())
    print(f"Columns: {len(columns)}")
    print(f"Rows:    {len(rows)}")

    if args.dry_run:
        print()
        print("DRY RUN: Parsing sample row (no DB write)...")
        sec_sample = parse_security_row(rows[0])
        print("  Securities:", list(sec_sample.keys())[:10], "...")
        prc_sample = parse_price_row(rows[0])
        print("  Prices:", prc_sample)
        div_sample = parse_dividend_row(rows[0])
        print("  Dividends:", div_sample)
        frp_sample = parse_floating_rate_row(rows[0])
        print("  Floating rate (ABRpD):", frp_sample)
        frp_sample_f = parse_floating_rate_row(rows[2])  # ABRpF is a floater
        print("  Floating rate (ABRpF):", frp_sample_f)
        cr_sample = parse_credit_rating_row(rows[0])
        print("  Credit ratings:", cr_sample)
        etf_sample = parse_etf_holding_for_symbol(rows[0], "PFF")
        print("  ETF PFF (ABRpD):", etf_sample)
        print()
        print("Done (dry run). Run without --dry-run to import.")
        return 0

    async def run_import() -> tuple[
        tuple[int, int], tuple[int, int], tuple[int, int], tuple[int, int],
        tuple[int, int], tuple[int, int],
    ]:
        sec = await import_securities(rows)
        prc = await import_prices(rows)
        div = await import_dividends(rows)
        frp = await import_floating_rate_params(rows)
        cr = await import_credit_ratings(rows)
        etf = await import_etf_holdings(rows, snapshot_date)
        return sec, prc, div, frp, cr, etf

    print()
    print("Importing to database...")
    (sec_ins, sec_upd), (prc_ins, prc_upd), (div_ins, div_upd), (frp_ins, frp_upd), (
        cr_ins,
        cr_upd,
    ), (etf_ins, etf_upd) = asyncio.run(run_import())
    print(f"  Securities: {sec_ins} inserted, {sec_upd} updated")
    print(f"  Prices: {prc_ins} inserted, {prc_upd} updated")
    print(f"  Dividends: {div_ins} inserted, {div_upd} updated")
    print(f"  Floating rate params: {frp_ins} inserted, {frp_upd} updated")
    print(f"  Credit ratings: {cr_ins} inserted, {cr_upd} updated")
    print(f"  ETF holdings: {etf_ins} inserted, {etf_upd} updated (snapshot: {snapshot_date})")

    print()
    print("Done. Ready for Step 9.8 (run full import, log row counts).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
