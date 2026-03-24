"""Invariants for notification_category_catalog (parity with classifiers and API)."""

from __future__ import annotations

import pytest

from notification_category_catalog import (
    ALLOWED_NEWS_CATEGORIES,
    ALLOWED_SEC_CATEGORIES,
    NEWS_CATEGORY_META,
    SEC_CATEGORY_META,
)


def test_catalog_non_empty_unique_keys() -> None:
    assert len(NEWS_CATEGORY_META) >= 1
    assert len(SEC_CATEGORY_META) >= 1
    news_keys = [c["key"] for c in NEWS_CATEGORY_META]
    sec_keys = [c["key"] for c in SEC_CATEGORY_META]
    assert len(news_keys) == len(set(news_keys))
    assert len(sec_keys) == len(set(sec_keys))


@pytest.mark.parametrize("meta", [NEWS_CATEGORY_META, SEC_CATEGORY_META])
def test_every_row_has_label_description_impact(meta: list[dict[str, str]]) -> None:
    for row in meta:
        assert row.get("key")
        assert row.get("label")
        assert row.get("description")
        assert row["impact"] in {"high", "medium", "low"}
