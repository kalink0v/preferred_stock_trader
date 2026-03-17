"""Test QOL login with real credentials and check the response."""
import asyncio
import re
import sys
import httpx

async def main():
    username = input("QOL username: ").strip()
    password = input("QOL password: ").strip()

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        # GET login page (pick up cookies)
        r1 = await client.get("https://www.quantumonline.com/login.cfm")
        print(f"GET login.cfm: {r1.status_code}")
        print(f"Cookies after GET: {dict(client.cookies)}")

        # POST login
        r2 = await client.post(
            "https://www.quantumonline.com/login_test.cfm",
            data={"acctname": username, "pswrd": password, "submit": "Login"},
        )
        print(f"\nPOST login_test.cfm: {r2.status_code}")
        print(f"Final URL after redirects: {r2.url}")
        print(f"Cookies after POST: {dict(client.cookies)}")

        body_lower = r2.text.lower()
        print(f"\nContains 'logout': {'logout' in body_lower}")
        print(f"Contains 'log out': {'log out' in body_lower}")
        print(f"Contains 'member': {'member' in body_lower}")
        print(f"Contains 'my account': {'my account' in body_lower}")
        print(f"Contains 'invalid': {'invalid' in body_lower}")
        print(f"Contains 'incorrect': {'incorrect' in body_lower}")

        # Show first 500 chars of body
        print(f"\nResponse body snippet:\n{r2.text[:800]}")

        # Try fetching a page that requires login
        if "logout" in body_lower or "my account" in body_lower:
            r3 = await client.get(
                "https://www.quantumonline.com/listwipo.cfm?type=IncomeIPOs",
            )
            print(f"\nGET IPO list page: {r3.status_code}")
            # Count ticker links
            links = re.findall(r"tickersymbol=([A-Z0-9\-]+)&sopt=symbol", r3.text, re.IGNORECASE)
            print(f"Ticker links found on IPO page: {len(set(links))}")
            if links:
                print("Sample tickers:", list(set(links))[:10])

asyncio.run(main())
