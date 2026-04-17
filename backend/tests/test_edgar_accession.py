"""Unit tests for :mod:`services.edgar_accession`."""

from __future__ import annotations

import pytest

from services.edgar_accession import extract_accession_number


class TestExtractAccessionNumber:
    def test_edgar_atom_index_url(self) -> None:
        url = (
            "https://www.sec.gov/Archives/edgar/data/1040971/"
            "000104097126000056/0001040971-26-000056-index.htm"
        )
        assert extract_accession_number(url) == "0001040971-26-000056"

    def test_fmp_final_link_document_url(self) -> None:
        url = (
            "https://www.sec.gov/Archives/edgar/data/1040971/"
            "000104097126000056/slg-20260331.htm"
        )
        assert extract_accession_number(url) == "0001040971-26-000056"

    def test_dashed_form_wins_over_undashed_folder(self) -> None:
        # If both representations appear, the canonical dashed form is taken
        # as-is rather than recomputed from the folder.
        url = (
            "https://www.sec.gov/Archives/edgar/data/123/"
            "000999999926000007/0009999999-26-000007-index.htm"
        )
        assert extract_accession_number(url) == "0009999999-26-000007"

    def test_relative_index_path(self) -> None:
        assert (
            extract_accession_number(
                "/Archives/edgar/data/1040971/000104097126000056/0001040971-26-000056-index.htm"
            )
            == "0001040971-26-000056"
        )

    def test_relative_finallink_path(self) -> None:
        assert (
            extract_accession_number(
                "/Archives/edgar/data/1040971/000104097126000056/doc.htm"
            )
            == "0001040971-26-000056"
        )

    @pytest.mark.parametrize("bad", [None, "", "   ", "not a url", "https://example.com/"])
    def test_unparseable_inputs_return_none(self, bad) -> None:
        assert extract_accession_number(bad) is None

    def test_folder_length_must_be_18(self) -> None:
        # 17 digits → not a valid accession folder, must not be matched.
        url = (
            "https://www.sec.gov/Archives/edgar/data/1040971/"
            "00010409712600005/doc.htm"
        )
        assert extract_accession_number(url) is None

    def test_folder_must_be_numeric(self) -> None:
        url = (
            "https://www.sec.gov/Archives/edgar/data/1040971/"
            "00010409712600005A/doc.htm"
        )
        assert extract_accession_number(url) is None

    def test_fmp_and_atom_urls_for_same_filing_collapse(self) -> None:
        """Both URL shapes must produce the *same* canonical accession — this
        is the whole point of the helper; it's what lets the upsert collapse
        the FMP and RSS paths into one row."""
        fmp = (
            "https://www.sec.gov/Archives/edgar/data/1040971/"
            "000104097126000056/slg-20260331.htm"
        )
        atom = (
            "https://www.sec.gov/Archives/edgar/data/1040971/"
            "000104097126000056/0001040971-26-000056-index.htm"
        )
        assert extract_accession_number(fmp) == extract_accession_number(atom)
