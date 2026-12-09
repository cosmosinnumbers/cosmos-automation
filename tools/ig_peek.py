"""Read-only: fetch one Instagram post (caption, type, date) by shortcode. Usage: python tools/ig_peek.py SHORTCODE
1) our own media list (Graph API), 2) instagram_oembed with the app token."""
import sys
import requests
from tools import meta_api as m

code = sys.argv[1]
c = m.cfg()
G = m.G
url = f"https://www.instagram.com/p/{code}/"
try:
    r = requests.get(f"{G}/instagram_oembed", params={"url": url, "access_token": f"{c['app_id']}|{c['app_secret']}"}, timeout=60)
    print("oembed", r.status_code, r.text[:1500])
except Exception as e:
    print("oembed error", type(e).__name__)
nxt = f"{G}/{c['ig_user_id']}/media"
params = {"fields": "shortcode,caption,media_type,permalink,timestamp,media_url,thumbnail_url", "limit": 50, "access_token": c["page_token"]}
for _ in range(10):
    r = requests.get(nxt, params=params, timeout=60)
    d = r.json()
    for it in d.get("data", []):
        if it.get("shortcode") == code:
            print("OWN MEDIA", it)
            sys.exit(0)
    nxt = d.get("paging", {}).get("next")
    params = None
    if not nxt:
        break
print("not found among own media")
