"""
Step 15.8: Create summary report for yield type coverage and nulls.

Run from backend directory:
  .venv\\Scripts\\python.exe scripts/report_m15_yield_coverage.py
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calculations.batch_cy import run_cy_batch
from database import async_session_maker
from models.calculated_metric import CalculatedMetric
from models.security import Security


@dataclass(frozen=True)
class MetricSpec:
    label: str
    attr: str


METRICS: list[MetricSpec] = [
    MetricSpec("CY", "cy"),
    MetricSpec("YTC Simple", "ytc_simple"),
    MetricSpec("YTC XIRR", "ytc_xirr"),
    MetricSpec("YTC30", "ytc30"),
    MetricSpec("Dividends Until Call", "dividends_until_call"),
    MetricSpec("YTM Simple", "ytm_simple"),
    MetricSpec("YTM XIRR", "ytm_xirr"),
    MetricSpec("Dividends Until Maturity", "dividends_until_maturity"),
    MetricSpec("YT30", "yt30"),
    MetricSpec("Dividends Until 30 Days", "dividends_until_30"),
    MetricSpec("YTW", "ytw"),
]


def _pct(non_null: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return (non_null / total) * 100.0


def _build_table(
    title: str,
    rows: list[tuple[str, int, int]],
) -> str:
    out = [f"### {title}", "", "| Metric | Non-Null | Null | Coverage |", "|---|---:|---:|---:|"]
    for label, non_null, total in rows:
        null_count = total - non_null
        out.append(
            f"| {label} | {non_null} | {null_count} | {_pct(non_null, total):.2f}% |"
        )
    out.append("")
    return "\n".join(out)


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate M15 yield coverage/null summary report."
    )
    parser.add_argument(
        "--skip-refresh",
        action="store_true",
        help="Skip run_cy_batch before reporting.",
    )
    parser.add_argument(
        "--out",
        type=str,
        default=str(
            Path(__file__).resolve().parents[2] / "docs" / "M15_YIELD_SUMMARY.md"
        ),
        help="Output markdown file path.",
    )
    args = parser.parse_args()

    async with async_session_maker() as session:
        refresh_result = None
        if not args.skip_refresh:
            refresh_result = await run_cy_batch(session)
            await session.commit()

        stmt = (
            select(Security.symbol, Security.rate_type, CalculatedMetric)
            .join(CalculatedMetric, CalculatedMetric.security_id == Security.id)
            .order_by(Security.symbol.asc())
        )
        rows = (await session.execute(stmt)).all()

    total = len(rows)
    if total == 0:
        raise SystemExit("No calculated metrics rows found. Run batch first.")

    overall_counts: dict[str, int] = {m.attr: 0 for m in METRICS}
    by_rate_type: dict[str, dict[str, int]] = {}
    by_rate_type_totals: dict[str, int] = {}

    missing_rank: list[tuple[str, int]] = []

    for symbol, rate_type, calc in rows:
        rt = rate_type or "NULL"
        by_rate_type_totals[rt] = by_rate_type_totals.get(rt, 0) + 1
        rt_counts = by_rate_type.setdefault(rt, {m.attr: 0 for m in METRICS})

        missing_for_symbol = 0
        for metric in METRICS:
            if getattr(calc, metric.attr) is not None:
                overall_counts[metric.attr] += 1
                rt_counts[metric.attr] += 1
            else:
                missing_for_symbol += 1
        missing_rank.append((symbol, missing_for_symbol))

    overall_rows = [
        (m.label, overall_counts[m.attr], total)
        for m in METRICS
    ]

    report_lines: list[str] = [
        "# Milestone 15.8 Yield Coverage Report",
        "",
        f"- Total securities with calculated metrics: **{total}**",
    ]
    if refresh_result is not None:
        report_lines.extend(
            [
                (
                    "- Batch refresh before report: "
                    f"processed={refresh_result['processed']}, "
                    f"updated={refresh_result['updated']}, "
                    f"created={refresh_result['created']}, "
                    f"skipped={refresh_result['skipped']}"
                ),
                "",
            ]
        )
    else:
        report_lines.append("- Batch refresh before report: skipped")
        report_lines.append("")

    report_lines.append(_build_table("Overall Coverage", overall_rows))

    for rt in sorted(by_rate_type_totals):
        rt_total = by_rate_type_totals[rt]
        rt_rows = [
            (m.label, by_rate_type[rt][m.attr], rt_total)
            for m in METRICS
        ]
        report_lines.append(_build_table(f"Coverage by rate_type = {rt}", rt_rows))

    missing_rank.sort(key=lambda x: x[1], reverse=True)
    report_lines.extend(
        [
            "### Top Symbols by Missing Yield Fields",
            "",
            "| Symbol | Missing Fields (out of 11) |",
            "|---|---:|",
        ]
    )
    for symbol, missing_count in missing_rank[:25]:
        report_lines.append(f"| {symbol} | {missing_count} |")
    report_lines.append("")

    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"Report written: {output_path}")
    print(f"Total rows: {total}")


if __name__ == "__main__":
    asyncio.run(main())
