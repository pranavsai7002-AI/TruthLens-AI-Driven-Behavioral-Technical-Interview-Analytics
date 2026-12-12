import os
import httpx
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()

if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    print("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in .env before running this check.")
else:
    try:
        headers = {"apikey": SUPABASE_SERVICE_ROLE_KEY}
        if SUPABASE_SERVICE_ROLE_KEY.count(".") == 2 and not SUPABASE_SERVICE_ROLE_KEY.startswith("sb_"):
            headers["Authorization"] = f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
        res = httpx.get(
            f"{SUPABASE_URL.rstrip('/')}/rest/v1/users?select=id&limit=1",
            headers=headers,
            timeout=10.0,
        )
        print("Supabase status:", res.status_code, res.text[:200])
    except Exception as e:
        print(f"Supabase connection failed: {e}")
