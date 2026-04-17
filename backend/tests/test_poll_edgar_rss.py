"""
Unit tests for poll_edgar_rss job.

Covers:
- _parse_atom_feed_entries: known-CIK entry extracted, unknown-CIK entry extracted
- poll_edgar_rss: known CIK filing classified, unknown CIK skipped, already-seen URL skipped
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jobs.poll_edgar_rss import (
    EdgarRssEntry,
    PollEdgarRssResult,
    _parse_atom_feed_entries,
    poll_edgar_rss,
)


# ---------------------------------------------------------------------------
# Minimal EDGAR Atom XML fixture
# ---------------------------------------------------------------------------

_ATOM_XML_TEMPLATE = """\
<?xml version="1.0" encoding="ISO-8859-1" ?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Latest Filings</title>
  <entry>
    <title>8-K - Acme Preferred Corp (0001234567) (Filer)</title>
    <link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/1234567/000123456726000001/0001234567-26-000001-index.htm"/>
    <id>urn:tag:sec.gov,2008:accession-number=0001234567-26-000001</id>
    <category scheme="https://www.sec.gov/" label="form type" term="8-K"/>
    <updated>2026-04-09T14:30:00-04:00</updated>
  </entry>
  <entry>
    <title>424B5 - Big Bank Corp (0009999999) (Filer)</title>
    <link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/9999999/000999999926000001/0009999999-26-000001-index.htm"/>
    <id>urn:tag:sec.gov,2008:accession-number=0009999999-26-000001</id>
    <category scheme="https://www.sec.gov/" label="form type" term="424B5"/>
    <updated>2026-04-09T14:35:00-04:00</updated>
  </entry>
</feed>
"""


class TestParseAtomFeedEntries:
    def test_parses_two_entries(self) -> None:
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        assert len(entries) == 2

    def test_first_entry_cik(self) -> None:
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        # Leading zeros stripped from 0001234567
        assert entries[0].cik == "1234567"

    def test_first_entry_form_type(self) -> None:
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        assert entries[0].form_type == "8-K"

    def test_first_entry_filed_at(self) -> None:
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        assert entries[0].filed_at == "2026-04-09"

    def test_second_entry_cik(self) -> None:
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        assert entries[1].cik == "9999999"

    def test_second_entry_form_type(self) -> None:
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        assert entries[1].form_type == "424B5"

    def test_invalid_xml_returns_empty(self) -> None:
        entries = _parse_atom_feed_entries("<not valid xml")
        assert entries == []


# ---------------------------------------------------------------------------
# Async helpers
# ---------------------------------------------------------------------------

def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# poll_edgar_rss integration (fully mocked)
# ---------------------------------------------------------------------------

@dataclass
class _StubClassifyResult:
    impact_level: str = "high"
    impact_category: str = "dividend_suspension"
    impact_reason: str = "Preferred dividend suspended."
    affected_tickers: list[str] = field(default_factory=list)
    expected_price_move: str = "-5-15%"
    matched_8k_items: list[str] = field(default_factory=list)
    keyword_score: int = 5
    matched_categories: list[str] = field(default_factory=list)
    classified_by: str = "content_rule"
    filing_content: str | None = None
    ai_summary: str | None = None
    trader_action: str | None = None
    common_price_impact: str | None = None
    preferred_price_impact: str | None = None
    llm_used: bool = False


def _make_fake_session_maker(known_ciks: dict, known_urls: set):
    """
    Returns an async_sessionmaker-like callable that yields fake sessions.

    First call (CIK load) returns security rows.
    Second call (known URLs check) returns filing URL rows.
    Subsequent calls (upsert) are no-ops.
    """
    call_count = 0

    class _FakeResult:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

        def scalars(self):
            return self

        def scalar_one_or_none(self):
            """Support ``.returning(...).scalar_one_or_none()`` on the upsert."""
            if not self._rows:
                return 1  # fake inserted id so alert dispatch paths exercise
            first = self._rows[0]
            if isinstance(first, tuple):
                return first[0]
            return first

    class _FakeSession:
        def __init__(self, rows):
            self._rows = rows
            self._execute_count = 0

        async def execute(self, stmt):
            result = _FakeResult(self._rows)
            self._rows = []  # only first execute returns data
            return result

        async def commit(self):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

    # Build rows for CIK query. Support either 2-tuple (sym, name) values
    # (legacy — treated as preferred with no common) or 3-tuple
    # (sym, common, name) for the new common-preferred resolution.
    cik_rows = []
    for cik, value in known_ciks.items():
        row = MagicMock()
        row.cik = cik
        if len(value) == 3:
            sym, common, name = value
        else:
            sym, name = value
            common = None
        row.symbol = sym
        row.common_stock_symbol = common
        row.company_name = name
        cik_rows.append(row)

    # Build rows for known-URL query
    url_rows = [(url,) for url in known_urls]

    sessions = [
        _FakeSession(cik_rows),
        # The url+accession existence check happens in a single session; the
        # fake session returns its rows on the first execute and empties out
        # on subsequent calls, which matches "URL match, no accession match".
        _FakeSession(url_rows),
        _FakeSession([]),  # upsert session
    ]

    session_index = 0

    class _FakeSessionMaker:
        def __call__(self):
            nonlocal session_index
            s = sessions[min(session_index, len(sessions) - 1)]
            session_index += 1
            return s

    return _FakeSessionMaker()


_EMPTY_ATOM = '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"></feed>'


class TestPollEdgarRss:
    def _make_http_client(self, feed_xml: str):
        """
        Return a fake httpx.AsyncClient that serves feed_xml for the first GET
        call and an empty Atom feed for all subsequent calls.

        This simulates having 3 EDGAR feeds where only one contains new entries,
        making per-feed entry counts predictable in assertions.
        """
        calls = {"count": 0}

        async def _get(url):
            calls["count"] += 1
            mock_response = MagicMock()
            mock_response.raise_for_status = MagicMock()
            mock_response.text = feed_xml if calls["count"] == 1 else _EMPTY_ATOM
            return mock_response

        mock_client = MagicMock()
        mock_client.get = _get
        mock_client.aclose = AsyncMock()
        return mock_client

    def test_known_cik_filing_is_classified(self) -> None:
        """A filing whose CIK matches a security is classified and counted."""
        known_ciks = {"1234567": ("ACME", "Acme Preferred Corp")}
        known_urls: set[str] = set()

        session_maker = _make_fake_session_maker(known_ciks, known_urls)
        http_client = self._make_http_client(_ATOM_XML_TEMPLATE)

        stub_result = _StubClassifyResult()

        with patch(
            "jobs.poll_edgar_rss.classify_filing",
            new=AsyncMock(return_value=stub_result),
        ):
            result: PollEdgarRssResult = _run(
                poll_edgar_rss(
                    session_maker=session_maker,
                    http_client=http_client,
                )
            )

        assert result.entries_matched_cik >= 1
        assert result.filings_classified == 1
        assert result.high == 1

    def test_unknown_cik_filing_is_skipped(self) -> None:
        """A filing whose CIK is not in our known set is silently ignored."""
        # Only the second entry's CIK (9999999) is unknown; first (1234567) is known
        known_ciks = {"1234567": ("ACME", "Acme Preferred Corp")}
        known_urls: set[str] = set()

        session_maker = _make_fake_session_maker(known_ciks, known_urls)
        http_client = self._make_http_client(_ATOM_XML_TEMPLATE)

        stub_result = _StubClassifyResult()

        with patch(
            "jobs.poll_edgar_rss.classify_filing",
            new=AsyncMock(return_value=stub_result),
        ):
            result: PollEdgarRssResult = _run(
                poll_edgar_rss(
                    session_maker=session_maker,
                    http_client=http_client,
                )
            )

        # Two entries parsed, only one matched (CIK 1234567)
        assert result.entries_parsed == 2
        assert result.entries_matched_cik == 1

    def test_already_seen_url_is_skipped(self) -> None:
        """A filing URL already in sec_filing_classifications is not re-classified."""
        known_ciks = {"1234567": ("ACME", "Acme Preferred Corp")}

        # Pre-populate known URLs with the URL we expect from the first entry
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        acme_url = entries[0].filing_url
        known_urls: set[str] = {acme_url}

        session_maker = _make_fake_session_maker(known_ciks, known_urls)
        http_client = self._make_http_client(_ATOM_XML_TEMPLATE)

        classify_mock = AsyncMock(return_value=_StubClassifyResult())

        with patch("jobs.poll_edgar_rss.classify_filing", new=classify_mock):
            result: PollEdgarRssResult = _run(
                poll_edgar_rss(
                    session_maker=session_maker,
                    http_client=http_client,
                )
            )

        assert result.entries_skipped_existing == 1
        assert result.filings_classified == 0
        classify_mock.assert_not_called()

    def test_known_accession_is_skipped(self) -> None:
        """A filing whose accession_number already exists (e.g. ingested via
        the FMP ``classify_sec_filings`` path with a different URL shape) is
        not re-classified. This is the core defence against duplicate LLM
        calls for the same SEC filing."""
        known_ciks = {"1234567": ("ACME", "Acme Preferred Corp")}

        # Accession parsed from the Atom URL in the fixture.
        entries = _parse_atom_feed_entries(_ATOM_XML_TEMPLATE)
        acme_entry = entries[0]
        from services.edgar_accession import extract_accession_number

        acme_accession = extract_accession_number(acme_entry.filing_url)
        assert acme_accession, "Fixture URL must have a parseable accession"

        # Custom fake sessions: first returns CIKs, second returns no URL
        # match but DOES return the accession as already known.
        class _Res:
            def __init__(self, rows):
                self._rows = rows

            def all(self):
                return self._rows

            def scalar_one_or_none(self):
                return None

            def scalars(self):
                return self

        class _Sess:
            def __init__(self, script):
                self._script = list(script)

            async def execute(self, stmt):
                return _Res(self._script.pop(0) if self._script else [])

            async def commit(self):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

        # Session 1: CIK query returns one row
        cik_row = MagicMock()
        cik_row.cik = "1234567"
        cik_row.symbol = "ACME"
        cik_row.common_stock_symbol = None
        cik_row.company_name = "Acme Preferred Corp"

        # Session 2: url query returns [] but accession query returns the
        # known accession tuple. The fake session drains its script per call.
        scripted_sessions = iter([
            _Sess([[cik_row]]),
            _Sess([[], [(acme_accession,)]]),
        ])

        class _Maker:
            def __call__(self):
                return next(scripted_sessions)

        http_client = self._make_http_client(_ATOM_XML_TEMPLATE)
        classify_mock = AsyncMock(return_value=_StubClassifyResult())

        with patch("jobs.poll_edgar_rss.classify_filing", new=classify_mock):
            result: PollEdgarRssResult = _run(
                poll_edgar_rss(
                    session_maker=_Maker(),
                    http_client=http_client,
                )
            )

        assert result.entries_skipped_existing == 1
        assert result.filings_classified == 0
        classify_mock.assert_not_called()

    def test_common_ticker_preferred_over_preferred_symbol(self) -> None:
        """When a matched Security has ``common_stock_symbol`` set, the
        classification row should be stored under the common ticker (not the
        preferred symbol). This keeps the RSS path aligned with the FMP path
        so the accession upsert collapses them to one row."""
        # Preferred SLGPI with common_stock_symbol=SLG for CIK 1234567.
        known_ciks = {"1234567": ("SLGPI", "SLG", "SL Green Realty Corp")}
        known_urls: set[str] = set()

        session_maker = _make_fake_session_maker(known_ciks, known_urls)
        http_client = self._make_http_client(_ATOM_XML_TEMPLATE)

        captured: dict = {}

        async def _spy_classify(**kwargs):
            captured.update(kwargs)
            return _StubClassifyResult(impact_level="low")

        with patch("jobs.poll_edgar_rss.classify_filing", new=_spy_classify):
            result: PollEdgarRssResult = _run(
                poll_edgar_rss(
                    session_maker=session_maker,
                    http_client=http_client,
                )
            )

        assert result.filings_classified == 1
        assert captured.get("symbol") == "SLG", (
            f"Expected common ticker SLG in classify_filing call, got {captured.get('symbol')!r}"
        )

    def test_no_known_ciks_returns_early(self) -> None:
        """When no CIKs are in the DB, the job returns without fetching feeds."""
        known_ciks: dict = {}
        known_urls: set[str] = set()

        session_maker = _make_fake_session_maker(known_ciks, known_urls)
        # Use a simple counter-based client to track calls
        get_calls: list[str] = []

        async def _counting_get(url: str):
            get_calls.append(url)
            mock_response = MagicMock()
            mock_response.raise_for_status = MagicMock()
            mock_response.text = _EMPTY_ATOM
            return mock_response

        mock_client = MagicMock()
        mock_client.get = _counting_get
        mock_client.aclose = AsyncMock()

        result: PollEdgarRssResult = _run(
            poll_edgar_rss(
                session_maker=session_maker,
                http_client=mock_client,
            )
        )

        assert result.filings_classified == 0
        assert get_calls == [], f"Expected no feed requests but got: {get_calls}"
