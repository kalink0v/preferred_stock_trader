from pathlib import Path

from scripts.import_rate_type import (
    _load_rate_type_rows,
    _normalize_symbol,
    _symbol_aliases,
)


def test_normalize_symbol_removes_non_alnum_and_uppercases():
    assert _normalize_symbol("bk-k") == "BKK"
    assert _normalize_symbol(" ABRpF ") == "ABRPF"


def test_symbol_aliases_support_db_and_csv_formats():
    aliases = _symbol_aliases("ABRpF")
    assert "ABRPF" in aliases
    assert "ABR-F" in aliases
    assert "ABRF" in aliases


def test_load_rate_type_rows_valid(tmp_path: Path):
    p = tmp_path / "rate_type.csv"
    p.write_text("rate_type,symbol\nFix,ABR-F\nFix-Reset,BK-K\n", encoding="utf-8")

    rows, errors = _load_rate_type_rows(p)
    assert errors == []
    assert rows == [("ABR-F", "Fix"), ("BK-K", "Fix-Reset")]


def test_load_rate_type_rows_invalid_rate_type(tmp_path: Path):
    p = tmp_path / "rate_type.csv"
    p.write_text("rate_type,symbol\nUnknown,ABR-F\n", encoding="utf-8")

    rows, errors = _load_rate_type_rows(p)
    assert rows == []
    assert len(errors) == 1
    assert "invalid rate_type" in errors[0]
