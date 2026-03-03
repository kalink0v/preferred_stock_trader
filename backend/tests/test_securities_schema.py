from routers.securities import SecurityResponse


def test_security_response_includes_rate_type():
    assert "rate_type" in SecurityResponse.model_fields
    assert "cusip" in SecurityResponse.model_fields
    assert "sedol" in SecurityResponse.model_fields
    assert "figi" in SecurityResponse.model_fields


def test_security_response_includes_classification_columns():
    """Step 20.1: Classification columns (Sector, SIC, GICS Industry)."""
    assert "sector" in SecurityResponse.model_fields
    assert "sic_classification" in SecurityResponse.model_fields
    assert "gics_industry" in SecurityResponse.model_fields


def test_security_response_includes_fundamentals_columns():
    """Step 20.2: Fundamentals columns."""
    assert "is_tax_deductible" in SecurityResponse.model_fields
    assert "ipo_date" in SecurityResponse.model_fields
    assert "years_since_ipo" in SecurityResponse.model_fields
    assert "current_annual_amount" in SecurityResponse.model_fields
    assert "fi_type" in SecurityResponse.model_fields
    assert "issue_size" in SecurityResponse.model_fields
    assert "market_cap" in SecurityResponse.model_fields


def test_security_response_includes_float_columns():
    """Step 20.3: Float columns (Benchmark, Rate, Spread, Min/Max, ARRC, Pro Rata)."""
    assert "benchmark_type" in SecurityResponse.model_fields
    assert "benchmark_rate" in SecurityResponse.model_fields
    assert "fixed_rate" in SecurityResponse.model_fields
    assert "fixed_spread" in SecurityResponse.model_fields
    assert "arrc_value" in SecurityResponse.model_fields
    assert "min_rate" in SecurityResponse.model_fields
    assert "max_rate" in SecurityResponse.model_fields
    assert "pro_rata" in SecurityResponse.model_fields


def test_security_response_includes_ratings_columns():
    """Step 20.4: Ratings columns (S&P, Moody's, Fitch with dates and outlook)."""
    assert "sp_rating" in SecurityResponse.model_fields
    assert "sp_outlook" in SecurityResponse.model_fields
    assert "sp_date" in SecurityResponse.model_fields
    assert "moodys_rating" in SecurityResponse.model_fields
    assert "moodys_outlook" in SecurityResponse.model_fields
    assert "moodys_date" in SecurityResponse.model_fields
    assert "fitch_rating" in SecurityResponse.model_fields
    assert "fitch_outlook" in SecurityResponse.model_fields
    assert "fitch_date" in SecurityResponse.model_fields


def test_security_response_includes_earnings_columns():
    """Step 20.5: Earnings columns (EPS, Estimated, Surprise, Next Report Date, etc.)."""
    assert "eps_report_date" in SecurityResponse.model_fields
    assert "eps" in SecurityResponse.model_fields
    assert "eps_estimated" in SecurityResponse.model_fields
    assert "eps_surprise" in SecurityResponse.model_fields
    assert "eps_fiscal_period" in SecurityResponse.model_fields
    assert "next_report_date" in SecurityResponse.model_fields
    assert "next_eps_estimated" in SecurityResponse.model_fields
    assert "next_fiscal_period" in SecurityResponse.model_fields


def test_security_response_includes_etf_holding_columns():
    """Step 20.6: ETF Holdings columns (shares for 14 ETFs)."""
    for etf in ("pff", "pgx", "fpe", "pgf", "vrp", "psk", "pfxf", "pffd", "eprf", "pffa", "pffv", "pffr", "spff", "pfld"):
        assert f"etf_{etf}" in SecurityResponse.model_fields


def test_security_response_includes_etf_pct_columns():
    """Step 20.7: ETF % of Issue columns (PFF %, PGX %, ..., PFLD %)."""
    for etf in ("pff", "pgx", "fpe", "pgf", "vrp", "psk", "pfxf", "pffd", "eprf", "pffa", "pffv", "pffr", "spff", "pfld"):
        assert f"etf_{etf}_pct" in SecurityResponse.model_fields


def test_security_response_includes_etf_mv_columns():
    """Step 20.8: ETF Market Value columns (PFF MV, PGX MV, ..., PFLD MV)."""
    for etf in ("pff", "pgx", "fpe", "pgf", "vrp", "psk", "pfxf", "pffd", "eprf", "pffa", "pffv", "pffr", "spff", "pfld"):
        assert f"etf_{etf}_mv" in SecurityResponse.model_fields


def test_security_response_includes_etf_delta_columns():
    """Step 20.9: ETF 10-Day Delta columns (PFF Delta, PGX Delta, ..., PFLD Delta)."""
    for etf in ("pff", "pgx", "fpe", "pgf", "vrp", "psk", "pfxf", "pffd", "eprf", "pffa", "pffv", "pffr", "spff", "pfld"):
        assert f"etf_{etf}_delta" in SecurityResponse.model_fields


def test_security_response_includes_etf_volume_pct():
    """Step 20.10: ETF % Volume column."""
    assert "etf_volume_pct" in SecurityResponse.model_fields
