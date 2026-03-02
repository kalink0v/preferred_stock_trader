"""
Import security rate_type classification from Sentian/rate_type.csv.

Expected CSV columns:
  - rate_type
  - symbol

Run from backend directory:
  python scripts/import_rate_type.py
  python scripts/import_rate_type.py --path "C:\\Users\\kalin\\...\\Sentian\\rate_type.csv"
  python scripts/import_rate_type.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import re
import sys
from pathlib import Path

# Add backend to path so imports work when run as script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from database import async_session_maker
from models.security import Security

ALLOWED_RATE_TYPES = {"Fix", "Float", "Fix-Float", "Fix-Reset", "Special"}


def _default_csv_path() -> Path:
    backend_dir = Path(__file__).resolve().parent.parent
    project_root = backend_dir.parent
    return project_root / "Sentian" / "rate_type.csv"


def _normalize_symbol(value: str) -> str:
    """
    Normalize symbols for matching across format variants.

    Examples:
    - BK-K -> BKK
    - BKpK -> BKPK
    - PMT-A -> PMTA
    - PMTA -> PMTA
    """
    token = (value or "").strip().upper()
    token = re.sub(r"[^A-Z0-9]", "", token)
    return token


def _symbol_aliases(symbol: str) -> set[str]:
    """
    Build comparable aliases for mixed ticker formats.

    Handles DB format like ABRpF and CSV format like ABR-F.
    """
    raw = (symbol or "").strip().upper()
    if not raw:
        return set()

    aliases = {raw, _normalize_symbol(raw)}

    # For symbols represented as ROOTpSERIES in DB, add ROOT-SERIES and ROOTSERIES.
    m = re.match(r"^([A-Z0-9]+)P([A-Z0-9]+)$", _normalize_symbol(raw))
    if m:
        root, series = m.group(1), m.group(2)
        aliases.add(f"{root}-{series}")
        aliases.add(f"{root}{series}")

    # Trailing-hyphen artifacts in source data (e.g., ETI-).
    aliases.add(raw.rstrip("-"))
    aliases.add(_normalize_symbol(raw.rstrip("-")))
    return {a for a in aliases if a}


def _load_rate_type_rows(csv_path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """
    Load valid rows from CSV and collect validation errors.

    Returns:
      - list of (symbol, rate_type)
      - list of validation error strings
    """
    rows: list[tuple[str, str]] = []
    errors: list[str] = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"symbol", "rate_type"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            return [], [f"CSV must contain columns: {sorted(required)}"]

        for idx, row in enumerate(reader, start=2):
            symbol = (row.get("symbol") or "").strip()
            rate_type = (row.get("rate_type") or "").strip()
            if not symbol:
                errors.append(f"Line {idx}: empty symbol")
                continue
            if rate_type not in ALLOWED_RATE_TYPES:
                errors.append(
                    f"Line {idx}: invalid rate_type '{rate_type}' for symbol '{symbol}'"
                )
                continue
            rows.append((symbol, rate_type))

    return rows, errors


async def import_rate_type(csv_path: Path, dry_run: bool = False) -> dict:
    """
    Import/upsert securities.rate_type using symbol matching.

    Match strategy:
    1) Exact symbol match
    2) Normalized symbol match (hyphen/case-insensitive)
    """
    csv_rows, validation_errors = _load_rate_type_rows(csv_path)
    if validation_errors:
        return {
            "updated": 0,
            "unchanged": 0,
            "unmatched": len(csv_rows),
            "invalid": len(validation_errors),
            "invalid_rows": validation_errors,
            "unmatched_symbols": [],
        }

    async with async_session_maker() as session:
        db_rows = (await session.execute(select(Security.id, Security.symbol, Security.rate_type))).all()
        exact_map = {row.symbol: (row.id, row.rate_type) for row in db_rows}

        alias_map: dict[str, list[tuple[int, str, str | None]]] = {}
        for row in db_rows:
            for alias in _symbol_aliases(row.symbol):
                alias_map.setdefault(alias, []).append((row.id, row.symbol, row.rate_type))

        updated = 0
        unchanged = 0
        unmatched_symbols: list[str] = []

        for symbol, new_rate_type in csv_rows:
            matched_id: int | None = None
            matched_symbol: str | None = None
            current_rate_type: str | None = None

            exact = exact_map.get(symbol)
            if exact:
                matched_id, current_rate_type = exact
                matched_symbol = symbol
            else:
                candidates: list[tuple[int, str, str | None]] = []
                seen_ids: set[int] = set()
                for alias in _symbol_aliases(symbol):
                    for item in alias_map.get(alias, []):
                        if item[0] not in seen_ids:
                            seen_ids.add(item[0])
                            candidates.append(item)
                if len(candidates) == 1:
                    matched_id, matched_symbol, current_rate_type = candidates[0]
                else:
                    unmatched_symbols.append(symbol)
                    continue

            if current_rate_type == new_rate_type:
                unchanged += 1
                continue

            if not dry_run and matched_id is not None:
                sec = await session.get(Security, matched_id)
                if sec is not None:
                    sec.rate_type = new_rate_type
                    updated += 1
            else:
                updated += 1

        if not dry_run:
            await session.commit()

    return {
        "updated": updated,
        "unchanged": unchanged,
        "unmatched": len(unmatched_symbols),
        "invalid": 0,
        "invalid_rows": [],
        "unmatched_symbols": unmatched_symbols,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Import security rate_type mapping.")
    parser.add_argument(
        "--path",
        type=str,
        default=str(_default_csv_path()),
        help="Path to rate_type.csv",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and match only, do not write to DB.",
    )
    args = parser.parse_args()

    csv_path = Path(args.path)
    if not csv_path.exists():
        print(f"CSV file not found: {csv_path}")
        raise SystemExit(1)

    result = await import_rate_type(csv_path=csv_path, dry_run=args.dry_run)

    print(f"CSV: {csv_path}")
    print(f"updated={result['updated']} unchanged={result['unchanged']} unmatched={result['unmatched']} invalid={result['invalid']}")

    if result["invalid_rows"]:
        print("\nInvalid rows:")
        for item in result["invalid_rows"][:100]:
            print(f"  - {item}")

    if result["unmatched_symbols"]:
        print("\nUnmatched symbols:")
        for sym in result["unmatched_symbols"][:200]:
            print(f"  - {sym}")


if __name__ == "__main__":
    asyncio.run(main())
