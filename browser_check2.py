"""
browser_check2.py - Pass A got 0 out of 300. WHY? Look closer.

The main script swallows every error silently (it just counts
"failed"), so a whole run can fail without telling us the reason.
This check takes the SAME first ordinary links that Pass A tried,
plus two control links, and for each one prints EVERYTHING:
  - the exact error, if the browser throws one
  - the page title the browser saw
  - how big the page's code was (a real article page is big;
    a block/error page is small)
  - the article title our extractor finds (or NONE)

It also uses a FRESH page (new tab) for every link and closes it
afterwards - the main script reuses one page for 300 links, and
if that one page breaks, everything after it can fail silently.

Run:  python browser_check2.py
Then send the full output back.
"""
import csv

from config30 import BROWSER_LINKS_CSV
from utils import extract_article

with open(BROWSER_LINKS_CSV, newline="", encoding="utf-8") as f:
    links = list(csv.DictReader(f))

paywall_names = {"New York Times", "WSJ", "Bloomberg"}
ordinary = [l for l in links if l["source"] not in paywall_names]
samples = ordinary[:8] + links[1200:1201] + links[2000:2001]
print("Samples (the first 8 are exactly what Pass A tried first):")
for s in samples:
    print(f"  [{s['source']}] {s['url'][:75]}")

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    try:
        browser = p.chromium.launch(channel="chrome", headless=False)
        print("\nBrowser: real Google Chrome")
    except Exception as e:
        print(f"\nReal Chrome would not start ({type(e).__name__}: {str(e)[:100]}); using Chromium")
        browser = p.chromium.launch(headless=False)
    ctx = browser.new_context()

    for link in samples:
        print(f"\n[{link['source']}] {link['url'][:75]}")
        page = ctx.new_page()          # a fresh tab for every link
        try:
            page.goto(link["url"], timeout=45000, wait_until="domcontentloaded")
            page.wait_for_timeout(3000)
            html = page.content()
            data = extract_article(html, link["url"], link["source"],
                                   {"title": link.get("rss_title", ""),
                                    "author": link.get("rss_author", ""),
                                    "published": link.get("rss_published", "")})
            print(f"  page title : {page.title()[:70]!r}")
            print(f"  page size  : {len(html)} characters")
            print(f"  extracted  : {(data.get('title') or 'NONE')[:65]!r}")
            print(f"  content    : {len(data.get('content') or '')} characters")
        except Exception as e:
            print(f"  ERROR      : {type(e).__name__}: {str(e)[:160]}")
        finally:
            try:
                page.close()
            except Exception:
                pass
    browser.close()

print("\nDone. Send this full output back - the ERROR lines and page sizes tell the story.")
