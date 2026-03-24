"""
Unit tests for M40 profile endpoints:
- password change logic
- notification preference validation
- notification-categories endpoint
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from notification_category_catalog import (
    ALLOWED_NEWS_CATEGORIES,
    ALLOWED_SEC_CATEGORIES,
    NEWS_CATEGORY_META,
    SEC_CATEGORY_META,
)
from routers.auth import (
    NotificationPreferencesUpdate,
    _mask_stripe_id,
    _validate_password_strength,
    get_notification_categories,
    update_notifications,
)


# ---------------------------------------------------------------------------
# Password change helpers
# ---------------------------------------------------------------------------


def test_validate_password_strength_accepts_strong_password() -> None:
    _validate_password_strength("StrongPass123!")


@pytest.mark.parametrize(
    ("password", "expected_fragment"),
    [
        ("short1A!", "at least 12 characters"),
        ("alllowercase123!", "uppercase"),
        ("ALLUPPERCASE123!", "lowercase"),
        ("NoNumbersHere!!", "number"),
        ("NoSpecial1234AB", "special"),
    ],
)
def test_validate_password_strength_rejects_weak_passwords(
    password: str,
    expected_fragment: str,
) -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_password_strength(password)

    assert exc_info.value.status_code == 400
    assert expected_fragment in exc_info.value.detail


def test_mask_stripe_id_returns_none_when_null() -> None:
    assert _mask_stripe_id(None) is None


def test_mask_stripe_id_masks_long_id() -> None:
    masked = _mask_stripe_id("cus_abc123xyz789")
    assert "****" in masked
    assert masked.startswith("cus_")
    assert masked.endswith("z789")


def test_mask_stripe_id_masks_short_id() -> None:
    assert _mask_stripe_id("short") == "****"


# ---------------------------------------------------------------------------
# Notification preference validation
# ---------------------------------------------------------------------------


def test_allowed_news_categories_contains_expected_keys() -> None:
    expected = {
        "dividend_action",
        "credit_event",
        "restructuring",
        "tender_exchange",
        "earnings_transcript",
        "capital_action",
        "earnings_coverage",
        "regulatory",
        "dividend_suspension",
        "redemption_notice",
        "credit_downgrade",
        "new_issuance",
        "general",
    }
    assert expected.issubset(ALLOWED_NEWS_CATEGORIES)


def test_allowed_sec_categories_contains_expected_keys() -> None:
    expected = {
        "material_agreement_termination",
        "bankruptcy_receivership",
        "default_triggering_event",
        "delisting_notice",
        "rights_modification",
        "financial_restatement",
        "change_in_control",
        "earnings_coverage",
        "auditor_change",
        "management_departure",
        "articles_amendment",
        "bylaws_amendment",
        "shareholder_vote",
        "new_issuance",
        "redemption_notice",
        "dividend_suspension",
        "preferred_delisting",
        "listed_notes",
        "other_events",
    }
    assert expected.issubset(ALLOWED_SEC_CATEGORIES)


def test_allowed_keys_match_catalog_meta_keys() -> None:
    assert ALLOWED_NEWS_CATEGORIES == {c["key"] for c in NEWS_CATEGORY_META}
    assert ALLOWED_SEC_CATEGORIES == {c["key"] for c in SEC_CATEGORY_META}


def _make_user_with_defaults() -> object:
    return SimpleNamespace(
        notify_news_enabled=False,
        notify_news_impact_high=True,
        notify_news_impact_medium=False,
        notify_news_categories=None,
        notify_sec_enabled=False,
        notify_sec_impact_high=True,
        notify_sec_impact_medium=False,
        notify_sec_categories=None,
        notify_price_enabled=False,
    )


class _FakeDB:
    async def flush(self) -> None:
        pass

    async def refresh(self, obj: object) -> None:
        pass


def _run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def test_update_notifications_accepts_valid_news_categories() -> None:
    user = _make_user_with_defaults()
    body = NotificationPreferencesUpdate(
        notify_news_enabled=True,
        notify_news_categories=["dividend_action", "credit_event"],
    )

    result = _run(update_notifications(body=body, current_user=user, db=_FakeDB()))  # type: ignore[arg-type]

    assert result.notify_news_enabled is True
    assert result.notify_news_categories == ["dividend_action", "credit_event"]


def test_update_notifications_rejects_invalid_news_category() -> None:
    user = _make_user_with_defaults()
    body = NotificationPreferencesUpdate(
        notify_news_categories=["dividend_action", "totally_fake_category"],
    )

    with pytest.raises(HTTPException) as exc_info:
        _run(update_notifications(body=body, current_user=user, db=_FakeDB()))  # type: ignore[arg-type]

    assert exc_info.value.status_code == 400
    assert "totally_fake_category" in exc_info.value.detail


def test_update_notifications_accepts_valid_sec_categories() -> None:
    user = _make_user_with_defaults()
    body = NotificationPreferencesUpdate(
        notify_sec_enabled=True,
        notify_sec_categories=["bankruptcy_receivership", "delisting_notice", "redemption_notice"],
    )

    result = _run(update_notifications(body=body, current_user=user, db=_FakeDB()))  # type: ignore[arg-type]

    assert result.notify_sec_enabled is True
    assert result.notify_sec_categories == [
        "bankruptcy_receivership",
        "delisting_notice",
        "redemption_notice",
    ]


def test_update_notifications_accepts_long_category_lists() -> None:
    """List cap raised so users can select most or all catalog keys."""
    user = _make_user_with_defaults()
    keys = sorted(ALLOWED_SEC_CATEGORIES)
    body = NotificationPreferencesUpdate(notify_sec_categories=keys)

    result = _run(update_notifications(body=body, current_user=user, db=_FakeDB()))  # type: ignore[arg-type]

    assert result.notify_sec_categories == keys


def test_update_notifications_rejects_invalid_sec_category() -> None:
    user = _make_user_with_defaults()
    body = NotificationPreferencesUpdate(
        notify_sec_categories=["change_in_control", "not_a_real_category"],
    )

    with pytest.raises(HTTPException) as exc_info:
        _run(update_notifications(body=body, current_user=user, db=_FakeDB()))  # type: ignore[arg-type]

    assert exc_info.value.status_code == 400
    assert "not_a_real_category" in exc_info.value.detail


def test_update_notifications_null_categories_accepted() -> None:
    """Null category array means 'all categories' -- must be accepted."""
    user = _make_user_with_defaults()
    body = NotificationPreferencesUpdate(
        notify_news_enabled=True,
        notify_news_categories=None,
    )

    result = _run(update_notifications(body=body, current_user=user, db=_FakeDB()))  # type: ignore[arg-type]

    assert result.notify_news_enabled is True
    assert result.notify_news_categories is None


def test_update_notifications_price_toggle() -> None:
    user = _make_user_with_defaults()
    body = NotificationPreferencesUpdate(notify_price_enabled=True)

    result = _run(update_notifications(body=body, current_user=user, db=_FakeDB()))  # type: ignore[arg-type]

    assert result.notify_price_enabled is True


# ---------------------------------------------------------------------------
# Notification categories endpoint
# ---------------------------------------------------------------------------


def test_get_notification_categories_returns_all_news_categories() -> None:
    result = _run(get_notification_categories())

    returned_keys = {c.key for c in result.news_categories}
    expected_keys = {c["key"] for c in NEWS_CATEGORY_META}
    assert returned_keys == expected_keys


def test_get_notification_categories_returns_all_sec_categories() -> None:
    result = _run(get_notification_categories())

    returned_keys = {c.key for c in result.sec_categories}
    expected_keys = {c["key"] for c in SEC_CATEGORY_META}
    assert returned_keys == expected_keys


def test_get_notification_categories_all_have_labels_and_descriptions() -> None:
    result = _run(get_notification_categories())

    for cat in result.news_categories + result.sec_categories:
        assert cat.label, f"Missing label for {cat.key}"
        assert cat.description, f"Missing description for {cat.key}"
        assert cat.impact in {"high", "medium", "low"}, f"Invalid impact for {cat.key}"


def test_get_notification_categories_impact_levels_correct() -> None:
    result = _run(get_notification_categories())

    high_news = {c.key for c in result.news_categories if c.impact == "high"}
    assert "dividend_action" in high_news
    assert "credit_event" in high_news

    medium_news = {c.key for c in result.news_categories if c.impact == "medium"}
    assert "capital_action" in medium_news
    assert "earnings_coverage" in medium_news

    high_sec = {c.key for c in result.sec_categories if c.impact == "high"}
    assert "bankruptcy_receivership" in high_sec
    assert "change_in_control" in high_sec

    medium_sec = {c.key for c in result.sec_categories if c.impact == "medium"}
    assert "auditor_change" in medium_sec
    assert "shareholder_vote" in medium_sec
