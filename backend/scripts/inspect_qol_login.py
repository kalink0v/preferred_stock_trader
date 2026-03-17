"""One-shot script to inspect the QOL login form."""
import re
import httpx

resp = httpx.get(
    "https://www.quantumonline.com/login.cfm",
    headers={"User-Agent": "Mozilla/5.0"},
    follow_redirects=True,
)
print("Status:", resp.status_code)

# Find all forms
forms = re.findall(r"<form[^>]*>.*?</form>", resp.text, re.IGNORECASE | re.DOTALL)
for i, f in enumerate(forms):
    action = re.search(r'action=["\']([^"\']*)["\']', f, re.IGNORECASE)
    method = re.search(r'method=["\']([^"\']*)["\']', f, re.IGNORECASE)
    inputs = re.findall(r"<input[^>]*>", f, re.IGNORECASE)
    print(f"\n--- Form {i+1} ---")
    print("  Action:", action.group(1) if action else "(none)")
    print("  Method:", method.group(1) if method else "(none)")
    for inp in inputs:
        name = re.search(r'name=["\']([^"\']*)["\']', inp, re.IGNORECASE)
        typ = re.search(r'type=["\']([^"\']*)["\']', inp, re.IGNORECASE)
        print(f"  INPUT name={name.group(1) if name else '?'} type={typ.group(1) if typ else '?'}")
