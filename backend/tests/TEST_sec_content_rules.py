"""
Validate content-rule classification against all 7 real filings from QA.
Tests the full pipeline: content fetch -> keyword rules -> LLM fallback.
"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from services.sec_filing_classifier import classify_filing

TEST_CASES = [
    # (label, symbol, form_type, cik, url, expected_level, expected_category)
    ("FHN preferred Series H",
     "FHN", "424B2", "36966",
     "https://www.sec.gov/Archives/edgar/data/36966/000093041326000677/c115733_424b2.htm",
     "high", "preferred_issuance"),

    ("GAIN baby bonds listed on Nasdaq",
     "GAIN", "424B2", "1321741",
     "https://www.sec.gov/Archives/edgar/data/1321741/000119312526046839/d88942d424b2.htm",
     "high", "listed_notes"),

    ("PSEC unlisted InterNotes",
     "PSEC", "424B2", "1287032",
     "https://www.sec.gov/Archives/edgar/data/1287032/000128703226000088/psec-20260302.htm",
     "low", "unlisted_notes"),

    ("HRZN merger proxy supplement",
     "HRZN", "424B3", "1487428",
     "https://www.sec.gov/Archives/edgar/data/1487428/000114036126008128/ef20067300_form424b3.htm",
     "low", "merger_proxy"),

    ("C big-bank MTN (no fetch needed)",
     "C", "424B2", "831001",
     "https://www.sec.gov/Archives/edgar/data/200245/000191870426006590/form424b2.htm",
     "low", "structured_note"),

    # New categories
    ("CCLD preferred conversion to common (8-K Item 3.03)",
     "CCLD", "8-K", "1582982",
     "https://www.sec.gov/Archives/edgar/data/1582982/000149315225009400/form8-k.htm",
     "high", "preferred_conversion"),

    ("EFC preferred redemption notice (8-K Item 8.01)",
     "EFC", "8-K", "1411342",
     "https://www.sec.gov/Archives/edgar/data/1411342/000162828026003730/efc-20260128.htm",
     "high", "redemption_notice"),

    ("Argo baby bond full redemption (6-K)",
     "ARBK", "6-K", "1841675",
     "https://www.sec.gov/Archives/edgar/data/1841675/000165495425013902/a4666l.htm",
     "high", "redemption_notice"),

    ("PartnerRe preferred delisting (6-K)",
     "PRE", "6-K", "911421",
     "https://www.sec.gov/Archives/edgar/data/911421/000091142124000028/jul2024delisting6-k.htm",
     "high", "preferred_delisting"),

    ("AHT preferred dividend suspension (8-K Item 8.01)",
     "AHT", "8-K", "1232582",
     "https://www.sec.gov/Archives/edgar/data/1232582/000123258226000002/aht-20260113.htm",
     "high", "dividend_suspension"),

    # New QA batch
    ("Cedar tender offer for Series C preferred below par",
     "CDR", "8-K", "761648",
     "https://www.sec.gov/Archives/edgar/data/761648/000121390024081565/ea0215519-8k_cedar.htm",
     "high", "tender_offer_preferred"),

    ("Cedar preferred repurchase program",
     "CDR", "8-K", "761648",
     "https://www.sec.gov/Archives/edgar/data/761648/000076164824000032/cdr-20240808.htm",
     "high", "tender_offer_preferred"),

    ("Enstar going-private merger (affects all preferred)",
     "ESGR", "8-K", "1363829",
     "https://www.sec.gov/Archives/edgar/data/1363829/000110465924083286/tm2420342d1_8k.htm",
     "high", "going_private_merger"),

    ("USM major asset sale — skipped (amount in digits, not billion/million)",
     "USM", "8-K", "821130",
     "https://www.sec.gov/Archives/edgar/data/821130/000110465924065327/tm2415626d1_8k.htm",
     "low", "financial_statements"),

    ("KeyCorp Reg FD minority investment — low impact",
     "KEY", "8-K", "91576",
     "https://www.sec.gov/Archives/edgar/data/91576/000119312524198310/d876079d8k.htm",
     "low", "regulation_fd"),

    # Regression: 424B7 common stock resale supplement with preferred ToC boilerplate
    ("BANC 424B7 voting common stock resale — NOT preferred_issuance",
     "BANC", "424B7", "1169770",
     "https://www.sec.gov/Archives/edgar/data/1169770/000114036126008253/ny20066096x2_424b7.htm",
     "medium", "common_equity_offering"),

    # Item 2.02 earnings release — brief 8-K wrapper pointing to Exhibit 99.1 press release.
    # Signal keywords are in the exhibit, not the 4KB window, so medium is correct.
    ("SuRo Capital 8-K Item 2.02 earnings (no signals in 4KB window)",
     "SSSS", "8-K", "1509470",
     "https://www.sec.gov/Archives/edgar/data/1509470/000149315226009475/form8-k.htm",
     "medium", "earnings_coverage"),
]

async def run():
    print(f"{'RESULT':<6} {'LABEL':<40} {'GOT':<30} {'EXPECTED'}")
    print("-" * 110)
    passed = 0
    for label, symbol, form, cik, url, exp_level, exp_cat in TEST_CASES:
        r = await classify_filing(
            symbol=symbol, company=symbol, form_type=form,
            filing_date="2026-03-01", description="",
            filing_url=url, cik=cik, use_llm=False,
        )
        got = f"{r.impact_level}/{r.impact_category}"
        exp = f"{exp_level}/{exp_cat}"
        ok = r.impact_level == exp_level and r.impact_category == exp_cat
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"{status:<6} {label:<40} {got:<30} {exp}  by={r.classified_by}")
        if not ok:
            print(f"       reason: {r.impact_reason}")
        await asyncio.sleep(1.0)  # SEC fair-use: 10 req/sec max; space out to avoid 429s

    print(f"\n{passed}/{len(TEST_CASES)} passed")

asyncio.run(run())
