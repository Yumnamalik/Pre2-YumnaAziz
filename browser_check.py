"""
browser_check.py - Why did the browser phase get 0 out of 20?

The first 20 Phase-2 links are New York Times links, and the
first 20 Phase-3 links are Bloomberg - the two hardest sites.
Both got 0. Guessing is useless; this test LOOKS at what the
browser actually receives.

It opens 5 sample links in TWO different browser modes:
  Mode 1: headless Chromium (what phase2_browser_big.py used)
  Mode 2: your real Google Chrome, visible window
and prints for every page: the page title the browser saw,
whether our code thinks it is blocked / a CAPTCHA page,
and the article title our extractor finds (or NONE).

If Mode 2 works and Mode 1 does not, the sites are detecting
the invisible test browser - and the fix is to use real Chrome.

Run:  python browser_check.py
(Watch the visible Chrome window when Mode 2 runs - if a
verification box appears for Bloomberg, solve it by hand.)
"""
import csv
import time

from config30 import BROWSER_LINKS_CSV
from utils import extract_article, looks_blocked, looks_like_captcha

with open(BROWSER_LINKS_CSV, newline="", encoding="utf-8") as f:
    links = list(csv.DictReader(f))

samples = []
for want in ["New York Times", "WSJ", "Bloomberg"]:
    samples += [l for l in links if l["source"] == want][:1]
samples += links[1200:1201]  # one deep Phase-1 failure, far from the paywall sites
samples += links[2000:2001]
print("Samples:", [(s["source"], s["url"][:60]) for s in samples])


def try_mode(page, link):
    try:
        page.goto(link["url"], timeout=45000, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        html = page.content()
        data = extract_article(html, link["url"], link["source"],
                               {"title": link.get("rss_title", ""),
                                "author": link.get("rss_author", ""),
                                "published": link.get("rss_published", "")})
        print(f"    page title seen by browser: {page.title()[:70]!r}")
        print(f"    blocked={looks_blocked(html)}  captcha={looks_like_captcha(html)}  "
              f"extracted title: {(data.get('title') or 'NONE')[:60]!r}")
    except Exception as e:
        print(f"    ERROR: {type(e).__name__}: {str(e)[:120]}")


from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    print("\n=== Mode 1: headless Chromium (the mode that got 0/20) ===")
    b = p.chromium.launch(headless=True)
    pg = b.new_page()
    for s in samples:
        print(f"  [{s['source']}] {s['url'][:70]}")
        try_mode(pg, s)
    b.close()

    print("\n=== Mode 2: real Google Chrome, visible ===")
    try:
        b2 = p.chromium.launch(channel="chrome", headless=False)
    except Exception as e:
        print(f"  Could not start Chrome ({e}); falling back to visible Chromium")
        b2 = p.chromium.launch(headless=False)
    pg2 = b2.new_page()
    for s in samples:
        print(f"  [{s['source']}] {s['url'][:70]}")
        try_mode(pg2, s)
    b2.close()

print("\nDone. Send this full output back - it tells us exactly which mode works.")
