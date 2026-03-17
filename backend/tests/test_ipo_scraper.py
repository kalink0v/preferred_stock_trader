"""
Unit tests for QuantumOnline IPO scraper.

Tests cover:
- ticker symbol conversion
- HTML parsing helpers (_parse_issue_size, _infer_frequency, _parse_date)
- IPO list page parsing
- Detail page parsing
- Job function with mocked service
"""

from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.quantumonline_service import (
    QOLIPOEntry,
    QOLSecurityDetail,
    _convert_qol_ticker_to_symbol,
    _infer_frequency,
    _parse_date,
    _parse_detail_page,
    _parse_issue_size,
    _parse_ipo_list_page,
)


# ---------------------------------------------------------------------------
# Ticker conversion
# ---------------------------------------------------------------------------

def test_convert_single_letter_series() -> None:
    assert _convert_qol_ticker_to_symbol("FHN-H") == "FHN-pH"


def test_convert_single_letter_lowercase_input() -> None:
    assert _convert_qol_ticker_to_symbol("fhn-h") == "FHN-pH"


def test_convert_bac_l() -> None:
    assert _convert_qol_ticker_to_symbol("BAC-L") == "BAC-pL"


def test_convert_p_prefix_series() -> None:
    """ALL-PH → ALL-pH (strip leading P in suffix)."""
    assert _convert_qol_ticker_to_symbol("ALL-PH") == "ALL-pH"


def test_convert_p_prefix_two_letters() -> None:
    assert _convert_qol_ticker_to_symbol("WFC-PQ") == "WFC-pQ"


def test_convert_no_dash_returns_unchanged() -> None:
    assert _convert_qol_ticker_to_symbol("AAPL") == "AAPL"


def test_convert_preserves_numeric_base() -> None:
    assert _convert_qol_ticker_to_symbol("T-A") == "T-pA"


# ---------------------------------------------------------------------------
# _parse_issue_size
# ---------------------------------------------------------------------------

def test_parse_issue_size_million() -> None:
    assert _parse_issue_size("16.00 Million Shares") == 16_000_000


def test_parse_issue_size_million_with_comma() -> None:
    assert _parse_issue_size("1,500,000 Shares") == 1_500_000


def test_parse_issue_size_thousand() -> None:
    assert _parse_issue_size("500 Thousand Shares") == 500_000


def test_parse_issue_size_none() -> None:
    assert _parse_issue_size(None) is None


def test_parse_issue_size_no_number() -> None:
    assert _parse_issue_size("No shares data") is None


def test_parse_issue_size_fractional_million() -> None:
    assert _parse_issue_size("4.50 million shares") == 4_500_000


# ---------------------------------------------------------------------------
# _infer_frequency
# ---------------------------------------------------------------------------

def test_infer_frequency_quarterly() -> None:
    assert _infer_frequency("1/10, 4/10, 7/10 & 10/10") == 4


def test_infer_frequency_semi_annual() -> None:
    assert _infer_frequency("3/15 & 9/15") == 2


def test_infer_frequency_monthly() -> None:
    months = ", ".join([f"{i}/1" for i in range(1, 13)])
    assert _infer_frequency(months) == 12


def test_infer_frequency_annual() -> None:
    assert _infer_frequency("6/30") == 1


def test_infer_frequency_none() -> None:
    assert _infer_frequency(None) is None


def test_infer_frequency_empty() -> None:
    assert _infer_frequency("") is None


# ---------------------------------------------------------------------------
# _parse_date
# ---------------------------------------------------------------------------

def test_parse_date_slash_format() -> None:
    assert _parse_date("03/06/2026") == date(2026, 3, 6)


def test_parse_date_long_month() -> None:
    assert _parse_date("March 6, 2026") == date(2026, 3, 6)


def test_parse_date_iso() -> None:
    assert _parse_date("2026-03-06") == date(2026, 3, 6)


def test_parse_date_na() -> None:
    assert _parse_date("N/A") is None


def test_parse_date_none() -> None:
    assert _parse_date(None) is None


def test_parse_date_empty() -> None:
    assert _parse_date("") is None


def test_parse_date_perpetual() -> None:
    assert _parse_date("Perpetual") is None


# ---------------------------------------------------------------------------
# IPO list page parsing
# ---------------------------------------------------------------------------

_IPO_LIST_HTML = """
<html><body>
<table>
  <tr>
    <td><a href="/search.cfm?tickersymbol=FHN-H&sopt=symbol">First Horizon Pref H</a></td>
    <td>Traditional Preferred Stock</td>
  </tr>
  <tr>
    <td><a href="/search.cfm?tickersymbol=BAC-L&sopt=symbol">Bank of America Pref L</a></td>
    <td>Traditional Preferred Stock</td>
  </tr>
  <tr>
    <td><a href="/some-other-link">Not a security</a></td>
  </tr>
</table>
</body></html>
"""


def test_parse_ipo_list_returns_entries() -> None:
    entries = _parse_ipo_list_page(_IPO_LIST_HTML)
    assert len(entries) == 2
    symbols = [e.qol_ticker for e in entries]
    assert "FHN-H" in symbols
    assert "BAC-L" in symbols


def test_parse_ipo_list_deduplicates() -> None:
    html = _IPO_LIST_HTML + """
    <table><tr>
      <td><a href="/search.cfm?tickersymbol=FHN-H&sopt=symbol">Duplicate</a></td>
    </tr></table>
    """
    entries = _parse_ipo_list_page(html)
    assert len(entries) == 2


def test_parse_ipo_list_empty_page() -> None:
    assert _parse_ipo_list_page("<html><body>No data</body></html>") == []


# ---------------------------------------------------------------------------
# Detail page parsing
# ---------------------------------------------------------------------------

_DETAIL_HTML = """
<html>
<head><title>FHN-H QuantumOnline</title></head>
<body>
<h2>First Horizon Corp 6.75% Non-Cumulative Preferred Stock, Series H</h2>
<table>
  <tr><td>CUSIP</td><td>320517840</td></tr>
  <tr><td>Exchange</td><td>NYSE</td></tr>
  <tr><td>Cpn Rate</td><td>6.75</td></tr>
  <tr><td>Ann Amt</td><td>1.6875</td></tr>
  <tr><td>LiqPref</td><td>25.00</td></tr>
  <tr><td>Call Date</td><td>04/10/2031</td></tr>
  <tr><td>Matur Date</td><td>N/A</td></tr>
  <tr><td>Dated</td><td>03/06/2026</td></tr>
  <tr><td>Distribution Dates</td><td>1/10, 4/10, 7/10 &amp; 10/10</td></tr>
  <tr><td>Security Type</td><td><a href="/sectype.cfm?type=TP">Traditional Preferred Stock</a></td></tr>
  <tr><td>15% Tax Rate</td><td>YES</td></tr>
  <tr><td>Moodys</td><td>Ba2</td></tr>
  <tr><td>S&amp;P</td><td>BB</td></tr>
</table>
<p>This security is junior to all senior and secured debt.</p>
<p>This offering consists of 16.00 million shares.</p>
<a href="/search.cfm?tickersymbol=FHN&sopt=symbol">Go to Parent Company's Record</a>
</body>
</html>
"""


def test_parse_detail_symbol_conversion() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.symbol == "FHN-pH"
    assert detail.qol_ticker == "FHN-H"


def test_parse_detail_cusip() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.cusip == "320517840"


def test_parse_detail_exchange() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.exchange == "NYSE"


def test_parse_detail_coupon() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.coupon == 6.75


def test_parse_detail_annual_amount() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.annual_amount == 1.6875


def test_parse_detail_par() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.par == 25.0


def test_parse_detail_call_date() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.call_date == date(2031, 4, 10)


def test_parse_detail_maturity_none() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.maturity_date is None


def test_parse_detail_ipo_date() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.ipo_date == date(2026, 3, 6)


def test_parse_detail_frequency() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.frequency == 4


def test_parse_detail_is_cumulative_false() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.is_cumulative is False


def test_parse_detail_tax_deductible() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.is_tax_deductible is True


def test_parse_detail_moodys_rating() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.moodys_rating == "Ba2"


def test_parse_detail_sp_rating() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.sp_rating == "BB"


def test_parse_detail_common_stock_symbol() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.common_stock_symbol == "FHN"


def test_parse_detail_rate_type_fixed() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.rate_type == "fixed"


def test_parse_detail_rate_type_floating() -> None:
    html = _DETAIL_HTML.replace("6.75% Non-Cumulative", "Floating Rate Non-Cumulative")
    detail = _parse_detail_page(html, "FHN-H")
    assert detail.rate_type == "floating"


def test_parse_detail_rate_type_fixed_to_float() -> None:
    html = _DETAIL_HTML.replace("6.75% Non-Cumulative", "Fixed-to-Float Non-Cumulative")
    detail = _parse_detail_page(html, "FHN-H")
    assert detail.rate_type == "fixed-to-float"


def test_parse_detail_issue_size() -> None:
    detail = _parse_detail_page(_DETAIL_HTML, "FHN-H")
    assert detail.issue_size == 16_000_000


def test_parse_detail_cumulative_true() -> None:
    html = _DETAIL_HTML.replace("Non-Cumulative", "Cumulative")
    detail = _parse_detail_page(html, "FHN-H")
    assert detail.is_cumulative is True


# ---------------------------------------------------------------------------
# Job function with mocked service
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_scrape_ipo_listings_no_new_securities() -> None:
    """Job returns early when all tickers are already in DB."""
    from jobs.scrape_ipo_listings import scrape_ipo_listings

    existing_detail = QOLSecurityDetail(
        qol_ticker="FHN-H",
        symbol="FHN-pH",
        company_name="First Horizon Pref H",
    )

    mock_session_maker = MagicMock()
    mock_session = AsyncMock()
    mock_session_maker.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_maker.return_value.__aexit__ = AsyncMock(return_value=False)

    mock_result = MagicMock()
    mock_result.all.return_value = [("FHN-pH",)]
    mock_session.execute = AsyncMock(return_value=mock_result)

    with patch(
        "jobs.scrape_ipo_listings.fetch_all_ipo_details",
        new=AsyncMock(return_value=[existing_detail]),
    ):
        result = await scrape_ipo_listings(session_maker=mock_session_maker)

    assert result.tickers_found == 1
    assert result.new_tickers == 0
    assert result.inserted == 0
    assert result.errors == []


@pytest.mark.anyio
async def test_scrape_ipo_listings_empty_response() -> None:
    """Job returns early when QOL returns no tickers."""
    from jobs.scrape_ipo_listings import scrape_ipo_listings

    mock_session_maker = MagicMock()

    with patch(
        "jobs.scrape_ipo_listings.fetch_all_ipo_details",
        new=AsyncMock(return_value=[]),
    ):
        result = await scrape_ipo_listings(session_maker=mock_session_maker)

    assert result.tickers_found == 0
    assert result.inserted == 0
    from jobs.scrape_ipo_listings import scrape_ipo_listings

    existing_detail = QOLSecurityDetail(
        qol_ticker="FHN-H",
        symbol="FHN-pH",
        company_name="First Horizon Pref H",
    )

    mock_session_maker = MagicMock()
    mock_session = AsyncMock()
    mock_session_maker.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_maker.return_value.__aexit__ = AsyncMock(return_value=False)

    mock_result = MagicMock()
    mock_result.all.return_value = [("FHN-pH",)]
    mock_session.execute = AsyncMock(return_value=mock_result)

    with patch(
        "jobs.scrape_ipo_listings.fetch_all_ipo_details",
        new=AsyncMock(return_value=[existing_detail]),
    ):
        result = await scrape_ipo_listings(session_maker=mock_session_maker)

    assert result.tickers_found == 1
    assert result.new_tickers == 0
    assert result.inserted == 0
    assert result.errors == []


@pytest.mark.anyio
async def test_scrape_ipo_listings_empty_response() -> None:
    """Job returns early when QOL returns no tickers."""
    from jobs.scrape_ipo_listings import scrape_ipo_listings

    mock_session_maker = MagicMock()

    with patch(
        "jobs.scrape_ipo_listings.fetch_all_ipo_details",
        new=AsyncMock(return_value=[]),
    ):
        result = await scrape_ipo_listings(session_maker=mock_session_maker)

    assert result.tickers_found == 0
    assert result.inserted == 0
