"""
Live test for llm_classifier.classify_article using real Groq API.
Run: python tests/TEST_llm_live.py
"""
import asyncio
from dotenv import load_dotenv
load_dotenv()  # Must be before importing llm_classifier so env vars are set

from services.llm_classifier import classify_article

async def test():
    print("Testing classify_article with real Groq API...\n")
    result = await classify_article(
        headline="Arbor Realty Trust Suspends Preferred Dividend Amid Liquidity Concerns",
        summary="The company announced it will suspend its quarterly preferred dividend payment effective immediately due to ongoing liquidity challenges.",
        matched_categories=["dividend_action", "series_specific"],
    )
    print(f"impact_level    : {result.impact_level}")
    print(f"impact_category : {result.impact_category}")
    print(f"affected_tickers: {result.affected_tickers}")
    print(f"price_move      : {result.expected_price_move}")
    print(f"reason          : {result.reason}")
    print(f"model_used      : {result.model_used}")
    print(f"tokens_used     : {result.tokens_used}")
    print(f"latency_ms      : {result.latency_ms}")
    print(f"parse_error     : {result.parse_error}")

asyncio.run(test())
