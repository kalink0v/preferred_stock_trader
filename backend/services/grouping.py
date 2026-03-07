"""
Shared grouping helpers for the Groups page and screener deep links.
"""

from __future__ import annotations

from sqlalchemy import case, func

from models.credit_rating import CreditRating
from models.floating_rate_param import FloatingRateParam
from models.security import Security

GROUP_BY_DIMENSIONS = (
    "sector",
    "gics_industry",
    "security_type",
    "fi_type",
    "rate_type",
    "seniority",
    "exchange",
    "sp_rating_bucket",
    "benchmark_type",
)

INVESTMENT_GRADE_SNP_RATINGS = (
    "AAA",
    "AA+",
    "AA",
    "AA-",
    "A+",
    "A",
    "A-",
    "BBB+",
    "BBB",
    "BBB-",
)


def sp_rating_bucket_for_value(value: str | None) -> str:
    """Map a raw S&P rating into the bucket used by the Groups page."""
    normalized = (value or "").strip().upper()
    if not normalized or normalized == "NR":
        return "Not Rated"
    if normalized in INVESTMENT_GRADE_SNP_RATINGS:
        return "Investment Grade"
    return "Speculative Grade"


def _trimmed_value(column):
    return func.nullif(func.trim(column), "")


def sp_rating_bucket_expression():
    normalized = func.upper(func.coalesce(func.trim(CreditRating.sp_rating), ""))
    return case(
        (normalized.in_(("", "NR")), "Not Rated"),
        (normalized.in_(INVESTMENT_GRADE_SNP_RATINGS), "Investment Grade"),
        else_="Speculative Grade",
    )


def benchmark_type_group_expression():
    trimmed = _trimmed_value(FloatingRateParam.benchmark_type)
    return case(
        (trimmed.is_(None), "None (fixed-rate)"),
        else_=trimmed,
    )


def grouping_expression_for_dimension(dimension: str):
    if dimension == "sector":
        return func.coalesce(_trimmed_value(Security.sector), "Unspecified")
    if dimension == "gics_industry":
        return func.coalesce(_trimmed_value(Security.gics_industry), "Unspecified")
    if dimension == "security_type":
        return func.coalesce(_trimmed_value(Security.security_type), "Unspecified")
    if dimension == "fi_type":
        return func.coalesce(_trimmed_value(Security.fi_type), "Unspecified")
    if dimension == "rate_type":
        return func.coalesce(_trimmed_value(Security.rate_type), "Unspecified")
    if dimension == "seniority":
        return func.coalesce(_trimmed_value(Security.seniority), "Unspecified")
    if dimension == "exchange":
        return func.coalesce(_trimmed_value(Security.exchange), "Unspecified")
    if dimension == "sp_rating_bucket":
        return sp_rating_bucket_expression()
    if dimension == "benchmark_type":
        return benchmark_type_group_expression()
    raise ValueError(f"Unsupported group dimension: {dimension}")

