"""
Unit tests for the SEC filing structured-facts pipeline.

Covers:

1. ``_extract_deterministic_flags`` regexes — unlisted-intent detection,
   listed-exchange+ticker extraction, delisting intent, tender expiration /
   early-tender / withdrawal / redemption dates, tender price / premium /
   pro-ration / min-condition / post-tender delisting.
2. ``_format_deterministic_flags_block`` / ``_format_flags_for_prompt`` —
   compact prompt rendering (empty-flag stays empty; listing_status and
   key_dates render predictably).
3. ``classify_sec_filing`` deterministic-flag backstop — when the LLM omits
   listing_status / key_dates / tender_details but deterministic flags
   detected them, the result should carry the flag values.
4. ``_coerce_listing_status`` / ``_coerce_key_dates`` /
   ``_coerce_tender_details`` — LLM JSON coercion rules.
5. 424B3/B4 tender-offer routing in ``_classify_424b_from_content``.
6. API response schema (``SecFilingDetailResponse``) includes the new fields.
"""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from config import settings as app_settings
from services.llm_classifier import (
    _coerce_key_dates,
    _coerce_listing_status,
    _coerce_tender_details,
    _format_deterministic_flags_block,
    classify_sec_filing,
)
from services.sec_filing_classifier import (
    _classify_424b_from_content,
    _extract_deterministic_flags,
    _format_flags_for_prompt,
)


# ---------------------------------------------------------------------------
# Helpers (reused from test_llm_classifier.py shape)
# ---------------------------------------------------------------------------


class _StubAsyncClient:
    """Minimal async context manager matching httpx.AsyncClient usage."""

    def __init__(self, post_impl: AsyncMock) -> None:
        self.post = post_impl
        self.aclose = AsyncMock()

    async def __aenter__(self) -> "_StubAsyncClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


def _patch_httpx_client(mock_post: AsyncMock):
    return patch(
        "httpx.AsyncClient",
        side_effect=lambda *args, **kwargs: _StubAsyncClient(mock_post),
    )


def _make_response(payload: dict, *, status_code: int = 200, tokens: int = 42) -> MagicMock:
    body = {
        "choices": [{"message": {"content": json.dumps(payload)}}],
        "usage": {"total_tokens": tokens},
    }
    mock = MagicMock()
    mock.status_code = status_code
    mock.json.return_value = body
    mock.raise_for_status = MagicMock()
    if status_code >= 400:
        mock.raise_for_status.side_effect = httpx.HTTPStatusError(
            "boom", request=MagicMock(), response=mock
        )
    return mock


# ---------------------------------------------------------------------------
# 1. Deterministic-flag regex extraction
# ---------------------------------------------------------------------------


class TestUnlistedIntent:
    """`unlisted` signal when issuer disclaims any listing intent."""

    def test_schwab_case_do_not_intend_to_apply_for_listing(self) -> None:
        text = (
            "Depositary Shares. We do not intend to apply for listing of the "
            "depositary shares on any securities exchange or for inclusion of "
            "the depositary shares in any automated dealer quotation system."
        )
        flags = _extract_deterministic_flags(text, form_type="424B5")
        assert flags.get("listing_status") == "unlisted"

    def test_will_not_be_listed_variant(self) -> None:
        text = "The depositary shares will not be listed on any securities exchange."
        flags = _extract_deterministic_flags(text, form_type="424B5")
        assert flags.get("listing_status") == "unlisted"

    def test_no_application_made_variant(self) -> None:
        text = "No application has been made to list the Notes on any exchange."
        flags = _extract_deterministic_flags(text, form_type="424B5")
        assert flags.get("listing_status") == "unlisted"


class TestListedApplication:
    def test_nyse_with_ticker(self) -> None:
        text = (
            "We intend to apply to list the Series J Preferred Stock on the "
            "New York Stock Exchange under the symbol \"SCHW-J\"."
        )
        flags = _extract_deterministic_flags(text, form_type="424B5")
        status = flags.get("listing_status", "")
        assert status.startswith("listed:NYSE")
        assert "SCHW-J" in status

    def test_nasdaq_without_ticker(self) -> None:
        text = (
            "Application will be made to list the notes on the Nasdaq Global "
            "Select Market."
        )
        flags = _extract_deterministic_flags(text, form_type="424B5")
        status = flags.get("listing_status", "")
        assert status.startswith("listed:Nasdaq")


class TestDelistingIntent:
    def test_voluntary_delist(self) -> None:
        text = (
            "The Company intends to voluntarily delist its preferred shares "
            "from the New York Stock Exchange and file a Form 25."
        )
        # Form 25 is also a delisting signal but voluntary delist wins first.
        flags = _extract_deterministic_flags(text, form_type="8-K")
        assert flags.get("listing_status") == "delisting_intent"


class TestKeyDates:
    def test_tender_expiration_captured(self) -> None:
        text = (
            "The tender offer will expire at 5:00 p.m., New York City time, "
            "on May 15, 2026, unless extended."
        )
        flags = _extract_deterministic_flags(text, form_type="SC TO-I")
        dates = flags.get("key_dates") or []
        labels = {d["label"] for d in dates}
        assert "Expiration" in labels
        exp = next(d for d in dates if d["label"] == "Expiration")
        assert "May 15, 2026" in exp["date"]

    def test_early_tender_deadline_captured(self) -> None:
        text = (
            "Holders who tender their Notes on or before the Early Tender Date "
            "of May 1, 2026 will receive the Early Tender Premium. "
            "The tender offer will expire on May 15, 2026."
        )
        flags = _extract_deterministic_flags(text, form_type="SC TO-I")
        dates = flags.get("key_dates") or []
        labels = {d["label"] for d in dates}
        assert "Early tender" in labels

    def test_redemption_date_captured(self) -> None:
        text = "The redemption date for the Series A Preferred is June 1, 2026."
        flags = _extract_deterministic_flags(text, form_type="8-K")
        dates = flags.get("key_dates") or []
        labels = {d["label"] for d in dates}
        assert "Redemption date" in labels


class TestTenderDetails:
    def test_tender_price_and_pro_ration_attached_only_for_tender_filings(self) -> None:
        text = (
            "This Tender Offer is being made by the Issuer. "
            "The tender offer consideration is $25.00 per share of Series A "
            "Preferred Stock. The offer is subject to a maximum tender amount "
            "of $500 million with pro-ration. Minimum tender condition: at "
            "least 50% of the outstanding Series A Preferred."
        )
        flags = _extract_deterministic_flags(text, form_type="SC TO-I")
        tender = flags.get("tender_details") or {}
        assert "tender_price_per_share" in tender
        assert "$25.00" in tender["tender_price_per_share"]
        assert "pro_ration" in tender
        assert "min_condition" in tender

    def test_tender_details_not_attached_when_not_tender_filing(self) -> None:
        # Similar dollar language but no tender/exchange-offer keyword anywhere.
        text = (
            "The purchase price is $25.00 per share for normal secondary market "
            "transactions. No other tender language here."
        )
        flags = _extract_deterministic_flags(text, form_type="424B5")
        # tender_details must be absent since filing is not a tender/exchange
        # offer (guards against false positives on preferred issuances).
        assert "tender_details" not in flags


# ---------------------------------------------------------------------------
# 2. Prompt block rendering
# ---------------------------------------------------------------------------


class TestFormatFlagsForPrompt:
    def test_empty_flags_renders_empty_string(self) -> None:
        assert _format_flags_for_prompt({}) == ""
        assert _format_flags_for_prompt(None) == ""  # type: ignore[arg-type]

    def test_listing_status_renders(self) -> None:
        out = _format_flags_for_prompt({"listing_status": "unlisted"})
        assert "listing_status: unlisted" in out
        assert out.startswith("DETERMINISTIC FLAGS")

    def test_key_dates_render_with_time(self) -> None:
        flags = {
            "key_dates": [
                {"label": "Expiration", "date": "May 15, 2026", "time": "5:00 p.m. ET"},
                {"label": "Early tender", "date": "May 1, 2026"},
            ]
        }
        out = _format_flags_for_prompt(flags)
        assert "Expiration: May 15, 2026 5:00 p.m. ET" in out
        assert "Early tender: May 1, 2026" in out


class TestFormatDeterministicFlagsBlockLLM:
    """The LLM-side render matches the classifier-side render (same contract)."""

    def test_empty_returns_empty_string(self) -> None:
        assert _format_deterministic_flags_block(None) == ""
        assert _format_deterministic_flags_block({}) == ""

    def test_tender_keys_are_prefixed(self) -> None:
        block = _format_deterministic_flags_block(
            {"tender_details": {"tender_price_per_share": "$25.00 per share"}}
        )
        assert "tender_tender_price_per_share: $25.00 per share" in block


# ---------------------------------------------------------------------------
# 3. LLM output coercion helpers
# ---------------------------------------------------------------------------


class TestCoerceListingStatus:
    def test_valid_token_kept(self) -> None:
        assert _coerce_listing_status("listed:NYSE:SCHW-J") == "listed:NYSE:SCHW-J"

    def test_empty_returns_none(self) -> None:
        assert _coerce_listing_status("") is None
        assert _coerce_listing_status(None) is None

    def test_trims_whitespace_and_trailing_punct(self) -> None:
        assert _coerce_listing_status("  unlisted.  ") == "unlisted"

    def test_non_string_rejected(self) -> None:
        assert _coerce_listing_status({"state": "unlisted"}) is None  # type: ignore[arg-type]
        assert _coerce_listing_status(["listed"]) is None  # type: ignore[arg-type]


class TestCoerceKeyDates:
    def test_valid_entries_preserved(self) -> None:
        dates = _coerce_key_dates(
            [
                {"label": "Expiration", "date": "2026-05-15", "time": "5:00 p.m. ET"},
                {"label": "Early tender", "date": "2026-05-01"},
            ]
        )
        assert dates is not None
        assert len(dates) == 2
        assert dates[0]["time"] == "5:00 p.m. ET"
        assert "time" not in dates[1]

    def test_drops_entries_with_no_label_or_date(self) -> None:
        dates = _coerce_key_dates(
            [
                {"label": "", "date": ""},
                {"label": "Expiration", "date": "2026-05-15"},
            ]
        )
        assert dates is not None and len(dates) == 1

    def test_non_list_returns_none(self) -> None:
        assert _coerce_key_dates("nope") is None
        assert _coerce_key_dates(None) is None
        # Empty list → None so UI can cleanly hide the card
        assert _coerce_key_dates([]) is None


class TestCoerceTenderDetails:
    def test_valid_dict_kept(self) -> None:
        out = _coerce_tender_details(
            {"tender_price_per_share": "$25.00", "early_tender_premium": "$0.50"}
        )
        assert out == {
            "tender_price_per_share": "$25.00",
            "early_tender_premium": "$0.50",
        }

    def test_drops_null_like_values(self) -> None:
        out = _coerce_tender_details(
            {
                "tender_price_per_share": "$25.00",
                "early_tender_premium": "",
                "pro_ration": "null",
                "min_condition": "N/A",
                "post_tender_listing": None,
            }
        )
        assert out == {"tender_price_per_share": "$25.00"}

    def test_non_dict_returns_none(self) -> None:
        assert _coerce_tender_details("nope") is None
        assert _coerce_tender_details(None) is None
        assert _coerce_tender_details({}) is None


# ---------------------------------------------------------------------------
# 4. 424B3/B4 tender-offer routing
# ---------------------------------------------------------------------------


class TestClassify424BTenderRouting:
    def test_424b3_with_tender_language_routes_to_tender_offer_preferred(self) -> None:
        # Language matches the _TENDER_PROSPECTUS_RE contract: "tender offer
        # for (any and all outstanding) <security>".
        text = (
            "Prospectus Supplement. Offer to purchase for cash — tender offer "
            "for any and all of the outstanding notes of the 6.50% Series due 2030."
        )
        result = _classify_424b_from_content(text, form_type="424B3")
        assert result is not None
        impact, category, _reason = result
        assert impact == "high"
        assert category == "tender_offer_preferred"

    def test_424b5_without_tender_language_is_not_misrouted_to_tender(self) -> None:
        # Plain 424B5 preferred issuance — should NOT be flagged as tender.
        text = (
            "Prospectus Supplement. We are offering 10,000,000 depositary "
            "shares, each representing 1/1000th interest in a share of our "
            "Series J Non-Cumulative Perpetual Preferred Stock."
        )
        result = _classify_424b_from_content(text, form_type="424B5")
        if result is not None:
            _impact, category, _reason = result
            assert category != "tender_offer_preferred"


# ---------------------------------------------------------------------------
# 5. classify_sec_filing deterministic-flag backstop
# ---------------------------------------------------------------------------


def test_backstop_overlays_listing_status_when_llm_omits_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Safety net: if deterministic_flags says 'unlisted' but the LLM forgot to
    emit listing_status, the final result must still expose 'unlisted'.
    """

    # LLM returns a valid response but with no listing_status / key_dates / tender_details.
    llm_payload = {
        "impact_level": "high",
        "impact_category": "preferred_issuance",
        "affected_tickers": ["SCHW-J"],
        "expected_price_move": "neutral",
        "reason": "New Series J preferred issuance.",
        "ai_summary": "Schwab issuing Series J preferred.",
        "trader_action": "watch",
        "common_price_impact": "minor dilution",
        "preferred_price_impact": "neutral",
    }
    mock_post = AsyncMock(return_value=_make_response(llm_payload))

    # Make sure we have an api key so we don't hit the no-key fallback branch.
    monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

    filing_content = (
        "Prospectus. We do not intend to apply for listing of the depositary "
        "shares on any securities exchange or for inclusion of the depositary "
        "shares in any automated dealer quotation system."
    )

    with _patch_httpx_client(mock_post):
        result = asyncio.run(
            classify_sec_filing(
                company="Charles Schwab Corp",
                form_type="424B5",
                filing_date="2026-04-10",
                description="Series J preferred issuance",
                filing_content=filing_content,
            )
        )

    # LLM omitted listing_status, but deterministic extraction detected
    # "unlisted" from the filing content and backstopped it into the result.
    assert result.listing_status == "unlisted"


def test_llm_supplied_listing_status_is_preserved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the LLM emits listing_status itself, it is not overwritten."""
    llm_payload = {
        "impact_level": "high",
        "impact_category": "preferred_issuance",
        "affected_tickers": ["ABC-J"],
        "expected_price_move": "neutral",
        "reason": "Issuance.",
        "ai_summary": "Listed preferred issuance.",
        "trader_action": "watch",
        "common_price_impact": "",
        "preferred_price_impact": "",
        "listing_status": "listed:NYSE:ABC-J",
    }
    mock_post = AsyncMock(return_value=_make_response(llm_payload))
    monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

    filing_content = (
        "We intend to apply to list the Series J Preferred Stock on the New "
        "York Stock Exchange under the symbol \"ABC-J\"."
    )

    with _patch_httpx_client(mock_post):
        result = asyncio.run(
            classify_sec_filing(
                company="ABC Corp",
                form_type="424B5",
                filing_date="2026-04-10",
                description="",
                filing_content=filing_content,
            )
        )

    assert result.listing_status == "listed:NYSE:ABC-J"


# ---------------------------------------------------------------------------
# 6. API response schema includes the new fields
# ---------------------------------------------------------------------------


def test_sec_filing_detail_response_schema_has_new_fields() -> None:
    from routers.sec_filings import SecFilingDetailResponse, SecFilingKeyDate

    fields = SecFilingDetailResponse.model_fields
    assert "listing_status" in fields
    assert "key_dates" in fields
    assert "tender_details" in fields

    # Construct an instance with representative payload to confirm the
    # schema accepts the shapes we emit from the classifier.
    payload = SecFilingDetailResponse(
        id=1,
        filing_url="https://www.sec.gov/Archives/test.htm",
        symbol="SCHW",
        form_type="424B5",
        filing_date="2026-04-10",
        impact_level="high",
        impact_category="preferred_issuance",
        impact_reason=None,
        affected_preferred_tickers=[],
        expected_price_move=None,
        matched_8k_items=[],
        classified_by="llm",
        ai_summary=None,
        trader_action=None,
        common_price_impact=None,
        preferred_price_impact=None,
        listing_status="unlisted",
        key_dates=[SecFilingKeyDate(label="Expiration", date="May 15, 2026", time=None)],
        tender_details={"tender_price_per_share": "$25.00"},
        filing_excerpt=None,
        related_securities=[],
    )
    assert payload.listing_status == "unlisted"
    assert payload.key_dates is not None and payload.key_dates[0].label == "Expiration"
    assert payload.tender_details == {"tender_price_per_share": "$25.00"}
