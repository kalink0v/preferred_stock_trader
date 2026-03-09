from dotenv import load_dotenv
import os

load_dotenv()
key = os.getenv("LLM_API_KEY", "")
provider = os.getenv("LLM_PROVIDER", "")
print(f"Provider : {provider}")
print(f"Key set  : {bool(key)}")
print(f"Key start: {key[:12]}..." if key else "Key start: (empty)")
