"""
phase2_browser_big.py - Browser phase for the 10,000-article project.

WHAT THIS DOES:
Phase 1 (threaded) finished with 7,155 rows. The links it could not
do - plus all NYT / WSJ / Bloomberg links - are waiting in
output/browser_links.csv (2,845 links). This file scrapes them
with a REAL BROWSER (Playwright driving Google Chrome), one by
one, like a human: open page -> wait -> scroll -> read the page.

WHAT THE DIAGNOSTICS TAUGHT US (browser_check.py, browser_check2.py):
1. The browser and the extractor WORK - Guardian and Axios articles
   came through perfectly in real Chrome.
2. The head of the "ordinary" queue is polluted with junk from the
   BBC sitemap: dead podcast/series pages (bbc.com/audio/...) that
   are not articles at all. They are skipped up front now.
3. Reusing ONE browser page for hundreds of links is fragile - the
   page died mid-run and every later link failed instantly and
   SILENTLY. So: a fresh page per link, the browser restarts every
   100 links, and every failure now PRINTS ITS REASON. No more
   silent zeros.

ORDER OF WORK:
- Pass A: the ordinary Phase-1 failures FIRST (the bulk, mostly
  easy sites).
- Pass B: NYT + WSJ, slower human-like waits, after the robot
  guards have had time to cool down.
- Pass C (Phase 3): Bloomberg only, persistent profile
  (browser_profile_big/), visible browser, up to 60 seconds for
  a human to solve a verification page if one appears and no
  article can be read. The script never solves CAPTCHAs itself.

RUN IT IN PARTS - THAT IS NORMAL:
RUN_LIMIT below says how many NEW links ONE PASS will try in one
run. Stop any time with Ctrl+C; RESUME is built in - links
already present in articles_10000.csv are always skipped.

FIRST TIME ONLY, install the browser engine:
    pip install playwright
    playwright install chromium
"""
import csv
import os
import random
import time

from config30 import OUTPUT_CSV, BROWSER_LINKS_CSV
from utils import extract_article, looks_like_captcha

FIELDS = ["source", "url", "title", "content", "published_time", "author"]

RUN_LIMIT = 2000       # per pass - raise it when you trust the run
PROFILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_profile_big")
JUNK_TITLES = {"bloomberg", "are you a robot?", "access denied", "just a moment...",
               "try searching for it instead", "page not found", "bbc"}
# URLs that are not text articles at all (BBC Sounds pages, tag/series pages...)
SKIP_URL_PARTS = ["/audio/", "/sounds/", "/programmes/", "/brand/", "/series/"]


def load_links():
    with open(BROWSER_LINKS_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_done_urls():
    done = set()
    if os.path.exists(OUTPUT_CSV):
        with open(OUTPUT_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done.add(row.get("url", ""))
    return done


def append_row(row):
    new_file = not os.path.exists(OUTPUT_CSV) or os.path.getsize(OUTPUT_CSV) == 0
    with open(OUTPUT_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        w.writerow(row)


def feed_entry_of(link):
    return {"title": link.get("rss_title", ""),
            "author": link.get("rss_author", ""),
            "published": link.get("rss_published", "")}


def real_title(data, page_title):
    """A page counts as scraped only if a REAL article title was found."""
    title = (data.get("title") or "").strip()
    if not title or title.lower() in JUNK_TITLES:
        return False
    if "are you a robot" in (page_title or "").lower():
        return False
    return True


def open_browser(p, phase3=False):
    if phase3:
        try:
            return p.chromium.launch_persistent_context(PROFILE_DIR, channel="chrome", headless=False)
        except Exception:
            return p.chromium.launch_persistent_context(PROFILE_DIR, headless=False)
    try:
        browser = p.chromium.launch(channel="chrome", headless=False)
    except Exception:
        browser = p.chromium.launch(headless=False)
    return browser.new_context()


def try_one(page, link, phase3=False):
    """Returns (row_or_None, reason_if_failed)."""
    url = link["url"]
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(int(random.uniform(2000, 3500)))
    try:
        page.mouse.wheel(0, 1600)
    except Exception:
        pass
    page.wait_for_timeout(int(random.uniform(600, 1200)))
    html = page.content()
    data = extract_article(html, url, link["source"], feed_entry_of(link))
    if not real_title(data, page.title()) and phase3 and looks_like_captcha(html):
        print("  Human verification appeared - solve it in the browser "
              "window, you have 60 seconds...")
        for _ in range(12):
            page.wait_for_timeout(5000)
            html = page.content()
            data = extract_article(html, url, link["source"], feed_entry_of(link))
            if real_title(data, page.title()):
                break
    if real_title(data, page.title()):
        return data, None
    return None, f"no real title (browser saw page: {page.title()[:40]!r}, {len(html)} chars)"


def csv_is_writable():
    """The CSV must not be open in Excel or another program - Windows
    locks an open file, and every row write then fails with
    PermissionError. Check once, before any browser work."""
    try:
        with open(OUTPUT_CSV, "a", encoding="utf-8"):
            pass
        return True
    except PermissionError:
        return False


def scrape_pass(links, phase3=False, limit=RUN_LIMIT, slow=False, label="Phase 2 (browser)"):
    """One browser pass over `links`. Every failure prints its reason."""
    from playwright.sync_api import sync_playwright

    if not csv_is_writable():
        print(f"{label}: STOPPED before starting - articles_10000.csv is OPEN in "
              "another program (Excel?). Close that program, then run this file again.")
        return 0

    done = load_done_urls()
    todo = [l for l in links if l["url"] not in done][:limit]
    print(f"{label}: {len(todo)} links to try in this run "
          f"({len(done)} rows already in the CSV)")
    written, skipped, reasons = 0, 0, {}
    start = time.time()

    def note(reason):
        key = reason.split("(")[0].strip() if reason else "unknown"
        reasons[key] = reasons.get(key, 0) + 1

    with sync_playwright() as p:
        ctx = None
        for i, link in enumerate(todo, 1):
            if any(part in link["url"] for part in SKIP_URL_PARTS):
                skipped += 1
                note("skipped - not an article URL")
                continue
            try:
                if ctx is None or (i % 100 == 1 and i > 1):
                    if ctx is not None:
                        ctx.close()
                    ctx = open_browser(p, phase3=phase3)   # fresh browser every 100 links
                page = ctx.new_page()                       # fresh page for every link
                try:
                    if slow:
                        page.wait_for_timeout(int(random.uniform(1500, 3000)))
                    row, reason = try_one(page, link, phase3=phase3)
                finally:
                    try:
                        page.close()
                    except Exception:
                        pass
                if row:
                    try:
                        append_row(row)
                        written += 1
                    except PermissionError:
                        print("  STOPPED: articles_10000.csv became locked (opened in "
                              "Excel?). Close it and run again - resume will continue here.")
                        if ctx is not None:
                            ctx.close()
                        return written
                else:
                    note(reason)
            except Exception as e:
                key = f"error: {type(e).__name__}"
                if key not in reasons:
                    print(f"  First {type(e).__name__}: {str(e)[:150]}")
                note(key)
                try:
                    ctx.close()
                except Exception:
                    pass
                ctx = None                                  # force a clean browser next link
            if i % 25 == 0:
                mins = (time.time() - start) / 60
                print(f"  ...{i}/{len(todo)} tried, {written} rows added, "
                      f"{skipped} skipped ({mins:.1f} min)")
        if ctx is not None:
            ctx.close()

    failed = len(todo) - written - skipped
    mins = (time.time() - start) / 60
    print(f"{label} finished this run: {written} new rows, {failed} failed, "
          f"{skipped} skipped as non-articles, {mins:.1f} min")
    if reasons:
        print("  Reasons:", "; ".join(f"{k} x{v}" for k, v in sorted(reasons.items())))
    return written


def main():
    links = load_links()
    paywall_names = {"New York Times", "WSJ"}
    ordinary = [l for l in links if l["source"] not in paywall_names and l["source"] != "Bloomberg"]
    paywall = [l for l in links if l["source"] in paywall_names]
    bloomberg = [l for l in links if l["source"] == "Bloomberg"]
    print(f"Browser links file: {len(links)} links "
          f"({len(ordinary)} ordinary, {len(paywall)} NYT/WSJ, {len(bloomberg)} Bloomberg)")
    scrape_pass(ordinary, label="Pass A - ordinary Phase-1 failures")
    if paywall:
        scrape_pass(paywall, slow=True, label="Pass B - NYT / WSJ (slow, human pace)")
    if bloomberg:
        scrape_pass(bloomberg, phase3=True, label="Pass C - Phase 3 Bloomberg (visible browser)")
    total = len(load_done_urls())
    print(f"\nTotal rows now in articles_10000.csv: {total}")
    print("Links that still fail stay in browser_links.csv - just run this file again "
          "to continue (resume), or use finish_fallback.py at the very end.")


if __name__ == "__main__":
    main()
