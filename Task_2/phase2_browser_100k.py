"""
phase2_browser_100k.py - Browser phase for the 100,000-article project.

Same proven design as Project 2 (real Chrome visible, fresh page per
link, browser restart every 100 links, every failure prints its
reason, junk titles rejected, non-article URLs skipped up front,
CSV writability pre-check, resume by skipping saved URLs) - with
two changes for THIS task:

1. NO MANUAL CAPTCHA STEP. The trainer's rule is AI automation, not
   a human window. When a page shows a CLASSIC puzzle CAPTCHA
   (reCAPTCHA v2 / hCaptcha), the code tries the automatic solver
   once (captcha_solver.py: sitekey -> solving service -> token ->
   submit). When a page shows a BEHAVIOUR guard (DataDome Press &
   Hold, PerimeterX slider, Turnstile score), no solve is attempted
   at all - those check the browser itself and Project 2 proved they
   cannot be passed from a code-driven browser. Such links fail
   honestly into the fallback.
2. Rows go to BOTH storages (CSV parts + Postgres) via storage100.py.

v6 CHANGES (October 2026, approved by the user - old saved rows untouched):
- Pass B tries 600 links per run (PASS_B_LIMIT): NYT/WSJ is the
  highest-yield pass, so it gets the bigger chunk.
- Junk URLs (/audio/, /series/, ...) are filtered BEFORE the limit,
  so Pass A spends its 300 tries on real links instead of burning
  most of them on instant skips (chunk 1 Pass A: 279 of 300).
- A link that fails in the browser twice (FAIL_CAP) is not opened
  again in later chunks. Counts live in
  output/browser_fail_counts.json and only decide which links are
  tried - saved rows are never touched, capped links stay queued
  for the fallback.
- Links Phase 1 already proved hopeless (HTTP 401 paywall, 404/410
  gone) are skipped without opening, using
  output/browser_fail_reasons.csv written by phase1_async.py v6.
  Links with no recorded reason are still tried as before.
- v6.1: SKIP_PASS_B flag - one word (True/False) flips the NYT/WSJ
  pass on or off per run, for hot-guard batches. Pass A is unaffected.

RUN IT IN PARTS - THAT IS NORMAL:
RUN_LIMIT below says how many NEW links ONE PASS tries in one run.
Stop any time with Ctrl+C; resume is built in.

FIRST TIME ONLY, install the browser engine:
    pip install playwright
    playwright install chromium
"""
import json
import os
import random
import time

from config100 import BROWSER_LINKS_CSV, CAPTCHA_API_KEY, OUTPUT_DIR, TARGET_ROWS
from storage100 import Store
from utils100 import extract_article, looks_like_captcha
from captcha_solver import (detect_captcha, extract_sitekey,
                            solve_with_service, inject_token_and_submit)

import csv

RUN_LIMIT = 300        # per pass - raise it when you trust the run
PASS_B_LIMIT = 600     # v6: NYT/WSJ pass only - it is the highest-yield
                       # pass (80% in chunk 1), so it gets the bigger chunk.
SKIP_PASS_B = True    # v6.1: set True to skip the NYT/WSJ pass in a run
                       # (guard hot / WSJ paywall batch wasting time).
                       # Pass A still runs, Pass C stays skipped.
                       # Set back to False after a cooldown gap to try
                       # Pass B again - each link still gets 2 chances.
SKIP_BLOOMBERG = True  # DataDome blocks Bloomberg every time (Project 2,
                       # and chunk 1 here: 0/300). Its links go to the
                       # fallback at the very end, never to the browser.
FAIL_CAP = 2           # v6: after this many browser failures, a link is
                       # not opened again in later chunks. It STAYS in
                       # browser_links.csv for the fallback - the cap only
                       # stops repeated wasted tries, it never deletes data.
FAIL_COUNT_FILE = os.path.join(OUTPUT_DIR, "browser_fail_counts.json")
REASONS_FILE = os.path.join(OUTPUT_DIR, "browser_fail_reasons.csv")
# v6: Phase-1 reasons that no browser can fix (login wall, page gone).
# Only links WITH a recorded reason in REASONS_FILE are skipped this
# way; links without a reason are still tried as before.
HOPELESS_REASONS = {"HTTP 401", "HTTP 404", "HTTP 410"}
PROFILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_profile_100k")
JUNK_TITLES = {"bloomberg", "are you a robot?", "access denied", "just a moment...",
               "try searching for it instead", "page not found", "bbc"}
SKIP_URL_PARTS = ["/audio/", "/sounds/", "/programmes/", "/brand/", "/series/"]


def load_links():
    with open(BROWSER_LINKS_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_fail_counts():
    """url -> how many times the browser already failed on it.
    Missing or broken file means 0 for every link (safe direction:
    retry, never skip on a guess)."""
    try:
        with open(FAIL_COUNT_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return {k: int(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_fail_counts(counts):
    """Atomic save (temp file + replace) so a Ctrl+C mid-save cannot
    corrupt the counts file. A failed save only loses counts (safe
    direction: retry), so it must never break the pass itself."""
    try:
        tmp = FAIL_COUNT_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(counts, f)
        os.replace(tmp, FAIL_COUNT_FILE)
    except Exception as e:
        print(f"  Warning: could not save fail counts ({type(e).__name__}).")


def load_reasons():
    """url -> Phase-1 failure reason, from browser_fail_reasons.csv
    (written by phase1_async.py v6). Empty dict if the file is absent:
    old queue links have no recorded reason and are tried normally."""
    reasons = {}
    try:
        with open(REASONS_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("url") and row.get("reason"):
                    reasons[row["url"]] = row["reason"]
    except Exception:
        pass
    return reasons


def select_todo(links, done, fail_counts, reasons_map, limit):
    """v6: decide which links ONE pass actually tries.

    Order matters: junk URLs and capped/hopeless links are removed
    BEFORE the limit is applied, so the limit counts real tries only.
    In v5, Pass A burned most of its 300 slots on instant junk skips.
    Returns (todo, junk_count, capped_count, hopeless_count).
    """
    todo, junk, capped, hopeless = [], 0, 0, 0
    for link in links:
        url = link["url"]
        if url in done:
            continue
        if any(part in url for part in SKIP_URL_PARTS):
            junk += 1
            continue
        if fail_counts.get(url, 0) >= FAIL_CAP:
            capped += 1
            continue
        if reasons_map.get(url, "") in HOPELESS_REASONS:
            hopeless += 1
            continue
        todo.append(link)
        if len(todo) >= limit:
            break
    return todo, junk, capped, hopeless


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
    if not real_title(data, page.title()) and looks_like_captcha(html):
        kind = detect_captcha(html)
        if kind in ("recaptcha", "hcaptcha"):
            # Classic puzzle CAPTCHA -> automatic solver, once, by code.
            sitekey = extract_sitekey(html)
            if sitekey:
                print("  Classic CAPTCHA found - trying the automatic solver...")
                token = solve_with_service(sitekey, url, CAPTCHA_API_KEY, kind=kind)
                if token and inject_token_and_submit(page, token, kind=kind):
                    html = page.content()
                    data = extract_article(html, url, link["source"], feed_entry_of(link))
            else:
                print("  Classic CAPTCHA found but no sitekey in the page - cannot solve.")
        else:
            # Behaviour guard (DataDome / PerimeterX / Turnstile):
            # no puzzle to solve, and solving is not attempted.
            print(f"  Behaviour guard ({kind}) - no automatic solve exists, "
                  "link goes to the fallback.")
    if real_title(data, page.title()):
        return data, None
    return None, f"no real title (browser saw page: {page.title()[:40]!r}, {len(html)} chars)"


def scrape_pass(links, store, phase3=False, limit=RUN_LIMIT, slow=False, label="Phase 2 (browser)"):
    """One browser pass over `links`. Every failure prints its reason."""
    from playwright.sync_api import sync_playwright

    if not store.csv_is_writable():
        print(f"{label}: STOPPED before starting - a CSV part is OPEN in "
              "another program (Excel?). Close that program, then run again.")
        return 0

    done = store.load_done_urls()
    if len(done) >= TARGET_ROWS:
        print(f"{label}: target of {TARGET_ROWS} already reached - nothing to do.")
        return 0
    # v6: junk / capped / hopeless links are removed BEFORE the limit,
    # so `limit` counts real browser tries only.
    fail_counts = load_fail_counts()
    reasons_map = load_reasons()
    todo, junk, capped, hopeless = select_todo(links, done, fail_counts,
                                               reasons_map, limit)
    print(f"{label}: {len(todo)} links to try in this run "
          f"({len(done)} rows already saved)")
    if junk or capped or hopeless:
        print(f"  Skipped without opening: {junk} junk URLs, {capped} links "
              f"after {FAIL_CAP} browser failures, {hopeless} hopeless "
              f"(paywall/gone in Phase 1) - all stay in browser_links.csv "
              "for the fallback.")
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
                        store.write_batch([row])
                        written += 1
                        fail_counts.pop(link["url"], None)  # success clears its history
                        if len(done) + written >= TARGET_ROWS:
                            print(f"  TARGET REACHED: {TARGET_ROWS} articles saved - "
                                  "stopping this pass now.")
                            save_fail_counts(fail_counts)
                            if ctx is not None:
                                ctx.close()
                            return written
                    except PermissionError:
                        print("  STOPPED: a CSV part became locked (opened in "
                              "Excel?). Close it and run again - resume continues here.")
                        save_fail_counts(fail_counts)
                        if ctx is not None:
                            ctx.close()
                        return written
                else:
                    fail_counts[link["url"]] = fail_counts.get(link["url"], 0) + 1
                    note(reason)
            except Exception as e:
                key = f"error: {type(e).__name__}"
                if key not in reasons:
                    print(f"  First {type(e).__name__}: {str(e)[:150]}")
                fail_counts[link["url"]] = fail_counts.get(link["url"], 0) + 1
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
                save_fail_counts(fail_counts)  # so a Ctrl+C keeps counts so far
        if ctx is not None:
            ctx.close()

    save_fail_counts(fail_counts)
    failed = len(todo) - written - skipped
    mins = (time.time() - start) / 60
    print(f"{label} finished this run: {written} new rows, {failed} failed, "
          f"{skipped} skipped as non-articles, {mins:.1f} min")
    if reasons:
        print("  Reasons:", "; ".join(f"{k} x{v}" for k, v in sorted(reasons.items())))
    return written


def main():
    store = Store()
    already = len(store.load_done_urls())
    if already >= TARGET_ROWS:
        print(f"Target of {TARGET_ROWS} already reached ({already} saved) - "
              "browser phase not needed.")
        store.close()
        return
    links = load_links()
    paywall_names = {"New York Times", "WSJ"}
    ordinary = [l for l in links if l["source"] not in paywall_names and l["source"] != "Bloomberg"]
    paywall = [l for l in links if l["source"] in paywall_names]
    bloomberg = [l for l in links if l["source"] == "Bloomberg"]
    print(f"Browser links file: {len(links)} links "
          f"({len(ordinary)} ordinary, {len(paywall)} NYT/WSJ, {len(bloomberg)} Bloomberg)")
    scrape_pass(ordinary, store, label="Pass A - ordinary Phase-1 failures")
    if paywall and not SKIP_PASS_B:
        scrape_pass(paywall, store, slow=True, limit=PASS_B_LIMIT,
                    label="Pass B - NYT / WSJ (slow, human pace)")
    elif paywall:
        print(f"Pass B - NYT / WSJ SKIPPED ({len(paywall)} links): "
              "SKIP_PASS_B is True - set it back to False after a "
              "cooldown gap to try Pass B again.")
    if bloomberg and not SKIP_BLOOMBERG:
        scrape_pass(bloomberg, store, phase3=True, label="Pass C - Phase 3 Bloomberg")
    elif bloomberg:
        print(f"Pass C - Bloomberg SKIPPED ({len(bloomberg)} links): DataDome "
              "blocks every link - these go to finish_fallback100.py at the end.")
    total = len(store.load_done_urls())
    db_count = store.db_count()
    store.close()
    print(f"\nTotal rows now saved: {total} (Postgres: {db_count})")
    print("Links that still fail stay in browser_links.csv - run this file again "
          "to continue (resume), or use finish_fallback100.py at the very end.")


if __name__ == "__main__":
    main()
