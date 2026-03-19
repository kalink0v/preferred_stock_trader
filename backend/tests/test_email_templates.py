"""
Tests for Phase 1, Step 1.2: Email template rendering.

Covers:
  - Each template renders without errors
  - HTML output contains expected content
  - Plain-text fallback is generated
  - Base template elements (header, footer, unsubscribe link) are present
  - Context defaults (app_url, current_year) are injected
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from services.email_templates import render


class TestBaseTemplate:
    """Verify shared layout elements across all templates."""

    def test_welcome_contains_header_and_footer(self) -> None:
        html, text = render("welcome.html", {"display_name": "Alice"})
        assert "Preferred Stock Trader" in html
        assert str(datetime.now(timezone.utc).year) in html
        assert "Preferred Stock Trader" in text

    def test_unsubscribe_url_appears_when_provided(self) -> None:
        html, _ = render("welcome.html", {
            "display_name": "Bob",
            "unsubscribe_url": "https://example.com/unsubscribe?token=xyz",
        })
        assert "https://example.com/unsubscribe?token=xyz" in html
        assert "Unsubscribe" in html

    def test_unsubscribe_link_absent_when_not_provided(self) -> None:
        html, _ = render("welcome.html", {"display_name": "Charlie"})
        assert "Unsubscribe" not in html

    def test_app_url_default_is_injected(self) -> None:
        html, _ = render("welcome.html", {})
        # Should contain the configured app_url (from settings)
        assert "http" in html  # at minimum the base URL is present


class TestWelcomeTemplate:
    def test_renders_with_display_name(self) -> None:
        html, text = render("welcome.html", {"display_name": "Alice"})
        assert "Alice" in html
        assert "Welcome" in html
        assert "Explore the Screener" in html

    def test_renders_without_display_name(self) -> None:
        html, text = render("welcome.html", {"display_name": None})
        assert "Welcome" in html
        # Should not have "None" in output
        assert "None" not in html

    def test_plaintext_fallback_has_content(self) -> None:
        _, text = render("welcome.html", {"display_name": "Alice"})
        assert "Welcome" in text
        assert len(text) > 50


class TestVerifyEmailTemplate:
    def test_renders_with_verify_url(self) -> None:
        html, text = render("verify_email.html", {
            "display_name": "Dave",
            "verify_url": "https://example.com/api/auth/verify-email?token=abc123",
        })
        assert "Verify" in html
        assert "https://example.com/api/auth/verify-email?token=abc123" in html
        assert "Dave" in html

    def test_plaintext_contains_verify_info(self) -> None:
        _, text = render("verify_email.html", {
            "display_name": "Dave",
            "verify_url": "https://example.com/verify",
        })
        assert "Verify" in text


class TestPasswordResetTemplate:
    def test_renders_with_reset_url(self) -> None:
        html, text = render("password_reset.html", {
            "reset_url": "https://example.com/reset-password?token=xyz",
        })
        assert "Reset" in html
        assert "https://example.com/reset-password?token=xyz" in html
        assert "1 hour" in html

    def test_plaintext_contains_reset_info(self) -> None:
        _, text = render("password_reset.html", {
            "reset_url": "https://example.com/reset",
        })
        assert "Reset" in text


class TestPasswordChangeConfirmationTemplate:
    def test_renders_confirmation(self) -> None:
        html, text = render("password_change_confirmation.html", {})
        assert "Password Changed" in html
        assert "successfully" in html

    def test_contains_forgot_password_link(self) -> None:
        html, _ = render("password_change_confirmation.html", {})
        assert "forgot-password" in html


class TestNewsAlertTemplate:
    def test_renders_with_all_fields(self) -> None:
        html, text = render("news_alert.html", {
            "impact_level": "high",
            "headline": "Major Bank Suspends Preferred Dividends",
            "impact_category": "dividend_action",
            "impact_reason": "Dividend suspension affects all series",
            "affected_tickers": ["BAC-PK", "BAC-PL"],
            "article_url": "https://example.com/article/123",
        })
        assert "HIGH" in html
        assert "Major Bank Suspends Preferred Dividends" in html
        assert "dividend_action" in html
        assert "BAC-PK" in html
        assert "BAC-PL" in html
        assert "https://example.com/article/123" in html

    def test_renders_without_optional_fields(self) -> None:
        html, _ = render("news_alert.html", {
            "impact_level": "medium",
            "headline": "Market Update",
            "impact_category": None,
            "impact_reason": None,
            "affected_tickers": None,
            "article_url": "https://example.com/article/456",
        })
        assert "MEDIUM" in html
        assert "Market Update" in html

    def test_impact_level_css_classes(self) -> None:
        html_high, _ = render("news_alert.html", {
            "impact_level": "high",
            "headline": "Test",
            "article_url": "#",
        })
        assert "impact-high" in html_high

        html_medium, _ = render("news_alert.html", {
            "impact_level": "medium",
            "headline": "Test",
            "article_url": "#",
        })
        assert "impact-medium" in html_medium


class TestSecAlertTemplate:
    def test_renders_with_all_fields(self) -> None:
        html, text = render("sec_alert.html", {
            "impact_level": "high",
            "filing_type": "8-K",
            "company_name": "Wells Fargo & Co",
            "impact_category": "rights_modification",
            "impact_reason": "Modification to Series Z preferred rights",
            "affected_tickers": ["WFC-PZ"],
            "filing_url": "https://sec.gov/filing/123",
        })
        assert "8-K" in html
        assert "Wells Fargo" in html
        assert "rights_modification" in html
        assert "WFC-PZ" in html
        assert "https://sec.gov/filing/123" in html

    def test_renders_without_optional_fields(self) -> None:
        html, _ = render("sec_alert.html", {
            "impact_level": "medium",
            "filing_type": "424B",
            "company_name": "Acme Corp",
            "impact_category": None,
            "impact_reason": None,
            "affected_tickers": None,
            "filing_url": "https://sec.gov/filing/456",
        })
        assert "424B" in html
        assert "Acme Corp" in html


class TestPriceAlertTemplate:
    def test_renders_with_above_threshold(self) -> None:
        html, text = render("price_alert.html", {
            "symbol": "PSA-PH",
            "direction": "above",
            "threshold_price": 25.50,
            "current_price": 26.10,
        })
        assert "PSA-PH" in html
        assert "above" in html
        assert "$25.50" in html
        assert "$26.10" in html
        assert "24 hours" in html

    def test_renders_with_below_threshold(self) -> None:
        html, text = render("price_alert.html", {
            "symbol": "NLY-PF",
            "direction": "below",
            "threshold_price": 20.00,
            "current_price": 19.85,
        })
        assert "NLY-PF" in html
        assert "below" in html
        assert "$20.00" in html
        assert "$19.85" in html

    def test_contains_security_link(self) -> None:
        html, _ = render("price_alert.html", {
            "symbol": "PSA-PH",
            "direction": "above",
            "threshold_price": 25.50,
            "current_price": 26.10,
        })
        assert "/security/PSA-PH" in html


class TestRenderFunction:
    """Verify the render() function itself."""

    def test_returns_tuple_of_two_strings(self) -> None:
        result = render("welcome.html", {"display_name": "Test"})
        assert isinstance(result, tuple)
        assert len(result) == 2
        html, text = result
        assert isinstance(html, str)
        assert isinstance(text, str)

    def test_missing_template_raises(self) -> None:
        with pytest.raises(Exception):
            render("nonexistent_template.html", {})

    def test_plaintext_strips_html_tags(self) -> None:
        html, text = render("welcome.html", {"display_name": "Test"})
        assert "<" not in text
        assert ">" not in text
