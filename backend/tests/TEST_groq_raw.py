"""
Raw Groq API test - bypasses all app code to isolate the issue.
Run: python tests/TEST_groq_raw.py
"""
import asyncio
import os
from dotenv import load_dotenv
import httpx

load_dotenv()

async def test():
    key = os.getenv("LLM_API_KEY", "")
    print(f"Key loaded : {bool(key)}")
    print(f"Key prefix : {key[:15]}...")
    print(f"Key length : {len(key)}")

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": "Say hello in one word."}],
        "max_tokens": 10,
    }

    print("\nSending request to Groq...")
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            json=payload,
            headers=headers,
        )
    print(f"Status     : {resp.status_code}")
    print(f"Response   : {resp.text[:500]}")

asyncio.run(test())
