"""
Fix CUSIP data quality issues in the securities table:
  1. Pad any CUSIP shorter than 9 chars with leading zeros (LPAD to 9).
  2. Set CUSIP for CpR = '172967242'.
  3. Correct PCGpX CUSIP from '69331C108' to '69331C306'.

Dry-run by default. Pass --apply to commit changes.
"""
import asyncio, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

DRY_RUN = "--apply" not in sys.argv

async def run():
    engine = create_async_engine(os.environ["DATABASE_URL"], echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as s:
        # ── Preview: short CUSIPs ────────────────────────────────────────────
        short = (await s.execute(text(
            "SELECT symbol, cusip, LENGTH(cusip) AS len "
            "FROM securities WHERE cusip IS NOT NULL AND LENGTH(cusip) < 9 "
            "ORDER BY LENGTH(cusip), symbol"
        ))).all()

        print(f"{'DRY RUN — no changes written' if DRY_RUN else 'APPLYING changes'}")
        print(f"\nSecurities with CUSIP < 9 chars ({len(short)}):")
        for sym, cusip, l in short:
            padded = cusip.zfill(9)
            print(f"  {sym:<12} {cusip!r:<12} ({l} chars)  ->  {padded!r}")

        # ── Preview: CpR ─────────────────────────────────────────────────────
        cpr = (await s.execute(text(
            "SELECT id, symbol, cusip FROM securities WHERE symbol = 'CpR'"
        ))).first()
        if cpr:
            print(f"\nCpR (id={cpr.id}): current CUSIP={cpr.cusip!r}  ->  '172967242'")
        else:
            print("\nCpR: NOT FOUND in securities table")

        # ── Preview: PCGpX ───────────────────────────────────────────────────
        pcg = (await s.execute(text(
            "SELECT id, symbol, cusip FROM securities WHERE symbol = 'PCGpX'"
        ))).first()
        if pcg:
            print(f"PCGpX (id={pcg.id}): current CUSIP={pcg.cusip!r}  ->  '69331C306'")
        else:
            print("PCGpX: NOT FOUND in securities table")

        if DRY_RUN:
            print("\n(dry run — pass --apply to execute)")
            await engine.dispose()
            return

        # ── Apply fixes ───────────────────────────────────────────────────────
        # 1. Pad all CUSIPs shorter than 9 chars
        r1 = await s.execute(text(
            "UPDATE securities "
            "SET cusip = LPAD(cusip, 9, '0') "
            "WHERE cusip IS NOT NULL AND LENGTH(cusip) < 9"
        ))
        print(f"\n[1] Padded {r1.rowcount} CUSIPs to 9 chars.")

        # 2. Set CpR CUSIP
        if cpr:
            r2 = await s.execute(text(
                "UPDATE securities SET cusip = '172967242' WHERE symbol = 'CpR'"
            ))
            print(f"[2] CpR CUSIP set ({r2.rowcount} row updated).")
        else:
            print("[2] CpR not found — skipped.")

        # 3. Fix PCGpX CUSIP
        if pcg:
            r3 = await s.execute(text(
                "UPDATE securities SET cusip = '69331C306' WHERE symbol = 'PCGpX'"
            ))
            print(f"[3] PCGpX CUSIP corrected ({r3.rowcount} row updated).")
        else:
            print("[3] PCGpX not found — skipped.")

        await s.commit()
        print("\nAll changes committed.")

        # ── Post-fix verification ─────────────────────────────────────────────
        still_short = (await s.execute(text(
            "SELECT symbol, cusip FROM securities "
            "WHERE cusip IS NOT NULL AND LENGTH(cusip) < 9"
        ))).all()
        print(f"\nPost-fix: securities with CUSIP < 9 chars: {len(still_short)}")
        if still_short:
            for sym, cusip in still_short:
                print(f"  {sym:<12} {cusip!r}")

        for sym in ("CpR", "PCGpX"):
            row = (await s.execute(text(
                f"SELECT symbol, cusip FROM securities WHERE symbol = :s"
            ), {"s": sym})).first()
            if row:
                print(f"  Verified {sym}: CUSIP={row.cusip!r}")

    await engine.dispose()

asyncio.run(run())
