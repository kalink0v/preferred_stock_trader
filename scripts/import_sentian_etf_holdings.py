"""
Import Sentian ETF Holdings CSVs into the etf_holdings table.

CSV format (updated with Weight columns):
  Row 1: "Reports" header (skip)
  Row 2: dates in every-other column: ["", "2026-01-05", "", "2026-01-06", ...]
  Row 3: column headers:              ["Symbol", "Shares", "Weight", "Shares", "Weight", ...]
  Row 4+: symbol, shares_d1, weight_d1, shares_d2, weight_d2, ...

Existing scraped snapshots are renamed: source set to '<etf>-scrapped'.
Sentian rows that were previously inserted (shares only) get weight_pct updated.

Usage:
  python scripts/import_sentian_etf_holdings.py [--dry-run]
"""

import argparse
import asyncio
import csv
from datetime import date, datetime
from pathlib import Path

import asyncpg

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).parent.parent
SENTIAN_DIR = BASE_DIR / "Sentian" / "ETF Holdings"

CSV_FILES = {
    "PFF": SENTIAN_DIR / "PFF-2026-01-01-to-2026-03-04-holdings_export.csv",
    "PGX": SENTIAN_DIR / "PGX-2026-01-01-to-2026-03-04-holdings_export.csv",
    "PGF": SENTIAN_DIR / "PGF-2026-01-01-to-2026-03-04-holdings_export.csv",
    "FPE": SENTIAN_DIR / "FPE-2026-01-01-to-2026-03-04-holdings_export.csv",
    "VRP": SENTIAN_DIR / "VRP-2026-01-01-to-2026-03-04-holdings_export.csv",
}

DB_URL = "postgresql://postgres:postgres@localhost:5432/pst_db"
NEW_SOURCE = "sentian"
SCRAPPED_SOURCE_SUFFIX = "-scrapped"


# ---------------------------------------------------------------------------
# CSV parser
# ---------------------------------------------------------------------------

def parse_csv(
    path: Path,
) -> tuple[list[date], list[tuple[str, list[int | None], list[float | None]]]]:
    """
    Parse the wide-format Sentian CSV.

    Returns (dates, rows) where:
      dates = list of date objects (one per trading day)
      rows  = list of (symbol, shares_list, weight_list)
              -- each list has len == len(dates); None for missing cells
    """
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows_raw = list(csv.reader(f))

    date_row = rows_raw[1]   # ["", "2026-01-05", "", "2026-01-06", ...]
    col_row = rows_raw[2]    # ["Symbol", "Shares", "Weight", ...]

    # Detect whether weight columns are present
    has_weight = len(col_row) > 2 and col_row[2].strip().lower() == "weight"

    # Build (date_index, is_weight) for each data column (skip col 0 = symbol)
    dates: list[date] = []
    col_map: list[tuple[int, bool]] = []  # (date_idx, is_weight)
    cur_date_idx = -1

    for col_i in range(1, len(date_row)):
        cell = date_row[col_i].strip()
        if cell:
            dates.append(datetime.strptime(cell, "%Y-%m-%d").date())
            cur_date_idx = len(dates) - 1

        if cur_date_idx < 0:
            continue

        is_weight = has_weight and col_row[col_i].strip().lower() == "weight"
        col_map.append((cur_date_idx, is_weight))

    n = len(dates)
    data: list[tuple[str, list[int | None], list[float | None]]] = []

    for row in rows_raw[3:]:
        if not row or not row[0].strip():
            continue
        symbol = row[0].strip()
        shares: list[int | None] = [None] * n
        weights: list[float | None] = [None] * n

        for rel_i, (d_idx, is_weight) in enumerate(col_map):
            raw = row[rel_i + 1].strip() if rel_i + 1 < len(row) else ""
            if not raw or raw.lower() == "null":
                continue
            try:
                if is_weight:
                    weights[d_idx] = float(raw)
                else:
                    shares[d_idx] = int(float(raw))
            except ValueError:
                pass

        data.append((symbol, shares, weights))

    return dates, data


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

async def build_symbol_map(conn: asyncpg.Connection) -> dict[str, int]:
    rows = await conn.fetch("SELECT id, symbol FROM securities")
    return {row["symbol"].upper(): row["id"] for row in rows}


async def rename_existing_scrapped(
    conn: asyncpg.Connection, etf_symbol: str, dry_run: bool
) -> int:
    """Tag our scraped rows with '<etf>-scrapped' so they're distinguishable."""
    suffix = etf_symbol.lower() + SCRAPPED_SOURCE_SUFFIX
    condition = (
        "etf_symbol = $1 "
        "AND (source IS NULL "
        "     OR (source NOT LIKE '%-scrapped' AND source != 'sentian'))"
    )
    if dry_run:
        count = await conn.fetchval(
            f"SELECT COUNT(*) FROM etf_holdings WHERE {condition}", etf_symbol
        )
        print(f"  [DRY-RUN] Would rename {count} existing rows -> source='{suffix}'")
        return count
    result = await conn.execute(
        f"UPDATE etf_holdings SET source = $2 WHERE {condition}", etf_symbol, suffix
    )
    count = int(result.split()[-1])
    print(f"  Renamed {count} existing rows -> source='{suffix}'")
    return count


# ---------------------------------------------------------------------------
# Per-ETF import
# ---------------------------------------------------------------------------

async def import_etf(
    conn: asyncpg.Connection,
    etf_symbol: str,
    csv_path: Path,
    symbol_map: dict[str, int],
    dry_run: bool,
) -> dict:
    print(f"\n{'='*60}")
    print(f"ETF: {etf_symbol}  CSV: {csv_path.name}")

    if not csv_path.exists():
        print(f"  ERROR: file not found: {csv_path}")
        return {}

    dates, rows = parse_csv(csv_path)
    print(f"  Dates: {len(dates)} ({dates[0]} to {dates[-1]})")
    print(f"  Symbols in CSV: {len(rows)}")
    has_weight = any(w is not None for _, _, wl in rows for w in wl)
    print(f"  Weight data: {'YES' if has_weight else 'NO'}")

    await rename_existing_scrapped(conn, etf_symbol, dry_run)

    # For UPDATE mode: load existing sentian row IDs keyed by (snap_date, security_id, raw_ticker)
    existing_ids: dict[tuple, int] = {}
    existing_dates: set[date] = set()
    if not dry_run:
        ex_rows = await conn.fetch(
            """SELECT id, snapshot_date, security_id, raw_ticker
               FROM etf_holdings
               WHERE etf_symbol = $1 AND source = $2""",
            etf_symbol, NEW_SOURCE,
        )
        for r in ex_rows:
            key = (r["snapshot_date"], r["security_id"], r["raw_ticker"])
            existing_ids[key] = r["id"]
            existing_dates.add(r["snapshot_date"])

    if existing_dates:
        print(f"  Found {len(existing_dates)} existing sentian date(s) — will UPDATE weight_pct")

    inserted = updated = matched = unmatched = 0

    for date_idx, snap_date in enumerate(dates):
        insert_batch: list[tuple] = []
        update_batch: list[tuple] = []  # (weight_pct, id)

        for symbol, shares_list, weight_list in rows:
            shares = shares_list[date_idx]
            weight = weight_list[date_idx]

            if shares is None:
                continue

            security_id = symbol_map.get(symbol.upper())
            raw_ticker = None if security_id else symbol

            if security_id:
                matched += 1
            else:
                unmatched += 1

            key = (snap_date, security_id, raw_ticker)
            existing_id = existing_ids.get(key)

            if existing_id:
                if weight is not None:
                    update_batch.append((weight, existing_id))
            else:
                insert_batch.append(
                    (etf_symbol, security_id, snap_date, shares, weight, NEW_SOURCE, raw_ticker, None, None)
                )

        if dry_run:
            print(
                f"  [DRY-RUN] {snap_date}: "
                f"insert {len(insert_batch)}, update weight {len(update_batch)}"
            )
            inserted += len(insert_batch)
            updated += len(update_batch)
        else:
            if insert_batch:
                await conn.executemany(
                    """INSERT INTO etf_holdings
                           (etf_symbol, security_id, snapshot_date, shares, weight_pct,
                            source, raw_ticker, raw_name, raw_cusip)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                       ON CONFLICT DO NOTHING""",
                    insert_batch,
                )
                inserted += len(insert_batch)

            if update_batch:
                await conn.executemany(
                    "UPDATE etf_holdings SET weight_pct = $1 WHERE id = $2",
                    update_batch,
                )
                updated += len(update_batch)

    print(f"  Inserted: {inserted} rows, Updated weight_pct: {updated} rows")
    print(f"  Matched: {matched}, Unmatched: {unmatched}")

    return {
        "etf": etf_symbol,
        "dates": len(dates),
        "symbols": len(rows),
        "inserted": inserted,
        "updated": updated,
        "matched": matched,
        "unmatched": unmatched,
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def main(dry_run: bool) -> None:
    print(f"Connecting to {DB_URL}")
    conn = await asyncpg.connect(DB_URL)

    try:
        symbol_map = await build_symbol_map(conn)
        print(f"Loaded {len(symbol_map)} securities from DB")

        totals = []
        for etf_symbol, csv_path in CSV_FILES.items():
            stats = await import_etf(conn, etf_symbol, csv_path, symbol_map, dry_run)
            if stats:
                totals.append(stats)

        print(f"\n{'='*60}")
        print("SUMMARY")
        print(
            f"{'ETF':<8} {'Dates':>6} {'Symbols':>8} "
            f"{'Inserted':>9} {'Updated':>8} {'Match%':>7}"
        )
        print("-" * 60)
        for s in totals:
            total_sym = s["matched"] + s["unmatched"]
            pct = f"{100*s['matched']/total_sym:.0f}%" if total_sym else "-"
            print(
                f"{s['etf']:<8} {s['dates']:>6} {s['symbols']:>8} "
                f"{s['inserted']:>9} {s['updated']:>8} {pct:>7}"
            )

        if dry_run:
            print("\n[DRY-RUN] No data was written. Remove --dry-run to commit.")
    finally:
        await conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing to DB")
    args = parser.parse_args()
    asyncio.run(main(args.dry_run))
