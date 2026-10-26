"""
phase1_async.py - ASYNC Phase 1 for the 100,000-article project.

WHY ASYNC INSTEAD OF THREADING THIS TIME:
Threading (Project 2) used 12 workers: each worker is a full thread
that mostly sits idle waiting for a website to answer. Async is one
program that juggles many downloads at once: while one website is
thinking, the program is already asking the next one. Same politeness
(per-domain limit of 2, same as before), far less wasted waiting.

HOW IT RUNS:
- Links come from output/discovered_100k.csv (made by discover_100k.py).
- v6: give a links file as the first argument to scrape ONLY that
  file (new sources): python phase1_async.py output/discovered_new.csv
  With no argument it uses output/discovered_100k.csv as before.
- v6.2: a links file may carry sources that are NOT in config100
  (new-source batches). Only known browser sources (NYT / WSJ /
  Bloomberg) go to the browser queue; every other source is tried
  here first. Before v6.2, unknown sources were wrongly sent to
  the browser queue untried (batch 1: 0 links to try).
- Phase-1 sources are scraped here. NYT / WSJ / Bloomberg links go
  straight to output/browser_links.csv for the browser phase.
- v6: non-article URLs (/audio/, /series/, ...) are skipped before
  downloading, per-source tried/saved/failed counts print at the
  end, and every failure's reason is also saved to
  output/browser_fail_reasons.csv for the browser phase.
- A pool of worker tasks downloads pages; a writer task saves rows
  in batches to the CSV parts AND to Postgres (storage100.py).
- Every failure is counted with its reason. After MAX_RETRIES, a
  failed link is written to browser_links.csv for the browser phase.
- EXACT-100,000 RULE: the writer saves rows only until TARGET_ROWS
  (100,000) articles with real content are saved, then stops the
  whole run. Fallback metadata rows are never counted toward it.
- RESUME: URLs already in the CSV parts or the database are skipped.

TEST FIRST: set QUICK_TEST = True below and run once - it scrapes
only 30 links, so a mistake costs seconds, not hours.
"""
import asyncio
import csv
import hashlib
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import aiohttp

from config100 import (SOURCES, DISCOVERED_CSV, BROWSER_LINKS_CSV,
                       HEADERS, MAX_CONCURRENT, PER_DOMAIN_LIMIT,
                       REQUEST_TIMEOUT, MAX_RETRIES, TARGET_ROWS)
from storage100 import Store, existing_parts
from utils100 import extract_article

QUICK_TEST = False       # True = only 30 links, for a first smoke test
QUICK_LIMIT = 30
BATCH_SIZE = 200         # rows the writer saves in one go

PHASE1_NAMES = {s["name"] for s in SOURCES if s["phase"] == 1}
# v6.2: known browser sources ONLY (NYT / WSJ / Bloomberg). A source
# that is not in this set is a phase-1 source - even if it is not in
# config100 at all (new-source batches live in new_sources100.py).
BROWSER_NAMES = {s["name"] for s in SOURCES if s["phase"] in (2, 3)}
JUNK_TITLE_WORDS = ("just a moment", "are you a robot", "access denied")
# v6: same non-article URL patterns as the browser phase.
PHASE1_SKIP_URL_PARTS = ["/audio/", "/sounds/", "/programmes/", "/brand/", "/series/"]
# v6: separate reasons file, so browser_links.csv never changes format.
REASONS_CSV = os.path.join(os.path.dirname(BROWSER_LINKS_CSV), "browser_fail_reasons.csv")


def _title_hash(title):
    norm = re.sub(r"[^a-z0-9]+", "", (title or "").lower())
    return hashlib.md5(norm.encode()).hexdigest()


def _is_junk(data):
    title = (data.get("title") or "").lower().strip()
    if not title:
        return True
    return any(w in title for w in JUNK_TITLE_WORDS)


def is_junk_url(url):
    """True for sitemap junk: audio pages, series pages, sections.
    These are not articles, so downloading them only wastes time."""
    return any(part in (url or "") for part in PHASE1_SKIP_URL_PARTS)


def build_todo(discovered, done, phase1_names):
    """Split discovered links into (todo, browser_links, skipped_junk).

    v6: junk URLs are counted separately and go nowhere - not to the
    download queue and not to the browser queue (the browser would
    skip them instantly anyway). Everything else behaves as before.
    """
    todo, browser_links, skipped_junk = [], [], 0
    for link in discovered:
        if link["source"] not in phase1_names:
            browser_links.append(link)   # NYT / WSJ / Bloomberg -> browser phase
            continue
        if link["url"] in done:
            continue
        if is_junk_url(link["url"]):
            skipped_junk += 1
            continue
        todo.append(link)
    return todo, browser_links, skipped_junk


async def fetch(session, url):
    """One download with retries and waiting time between tries.
    Always returns (html_or_None, error_or_None)."""
    last_error = "fetch failed"
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            async with session.get(url, timeout=REQUEST_TIMEOUT) as resp:
                if resp.status == 200:
                    return await resp.text(), None
                if resp.status == 429:
                    retry_after = resp.headers.get("Retry-After")
                    wait = min(30, int(retry_after)) if (retry_after or "").isdigit() else 5
                    await asyncio.sleep(wait)
                    last_error = "HTTP 429 (rate limited)"
                    continue
                last_error = f"HTTP {resp.status}"
                if resp.status >= 500:
                    await asyncio.sleep(2 * attempt)
                    continue
                return None, last_error
        except Exception as e:
            last_error = f"{type(e).__name__}"
            await asyncio.sleep(2 * attempt)
    return None, last_error


async def worker(name, queue, out_queue, session, parse_pool, loop, stats, seen_titles, target_event):
    while True:
        link = await queue.get()
        if link is None:
            queue.task_done()
            return
        if target_event.is_set():
            # Target reached - drain the queue without fetching more.
            queue.task_done()
            continue
        # v6: per-source counts + failure reasons (setdefault keeps this
        # safe even if stats was built without the new keys).
        src = link["source"]
        per = stats.setdefault("per_source", {}).setdefault(
            src, {"tried": 0, "failed": 0, "written": 0})
        html, error = await fetch(session, link["url"])
        if html is None:
            err = error or "fetch failed"
            stats["failed"][err] = stats["failed"].get(err, 0) + 1
            stats["failed_links"].append(link)
            per["failed"] += 1
            stats.setdefault("failed_reasons", []).append(
                {"url": link["url"], "source": src, "reason": err})
        else:
            feed_entry = {"title": link.get("rss_title", ""),
                          "author": link.get("rss_author", ""),
                          "published": link.get("rss_published", "")}
            data = await loop.run_in_executor(
                parse_pool, extract_article, html, link["url"], link["source"], feed_entry)
            title_hash = _title_hash(data.get("title", ""))
            if _is_junk(data):
                stats["failed"]["no real title"] = stats["failed"].get("no real title", 0) + 1
                stats["failed_links"].append(link)
                per["failed"] += 1
                stats.setdefault("failed_reasons", []).append(
                    {"url": link["url"], "source": src, "reason": "no real title"})
            elif not (data.get("content") or "").strip():
                # Blocked/paywalled page: no readable text at all. Do not
                # save an empty row here - the browser phase may still
                # read it with real Chrome, so it goes to browser_links.
                stats["failed"]["empty content"] = stats["failed"].get("empty content", 0) + 1
                stats["failed_links"].append(link)
                per["failed"] += 1
                stats.setdefault("failed_reasons", []).append(
                    {"url": link["url"], "source": src, "reason": "empty content"})
            elif title_hash in seen_titles:
                # Same story already saved from another source - skip, do not duplicate.
                # (Duplicates are NOT sent to the browser phase: the story is already saved.)
                stats["duplicates"] = stats.get("duplicates", 0) + 1
            else:
                seen_titles.add(title_hash)
                await out_queue.put(data)
        stats["tried"] += 1
        per["tried"] += 1
        queue.task_done()


async def writer(out_queue, store, loop, stats, target_event):
    """The ONLY place rows are saved - and it enforces the exact cap:
    once initial + written reaches TARGET_ROWS, no more rows are
    saved and the whole run is signalled to stop."""
    batch = []

    def remaining():
        return TARGET_ROWS - stats["initial"] - stats["written"]

    def count_written(rows):
        # v6: per-source saved counts, from the exact batches written.
        for r in rows:
            ps = stats.setdefault("per_source", {}).setdefault(
                r["source"], {"tried": 0, "failed": 0, "written": 0})
            ps["written"] += 1

    while True:
        row = await out_queue.get()
        if row is None:
            if batch and remaining() > 0:
                batch = batch[:remaining()]
                await loop.run_in_executor(None, store.write_batch, batch)
                stats["written"] += len(batch)
                count_written(batch)
            if remaining() <= 0:
                target_event.set()
            out_queue.task_done()
            return
        if target_event.is_set():
            out_queue.task_done()  # target reached - discard, do not save
            continue
        batch.append(row)
        if len(batch) >= BATCH_SIZE:
            if remaining() <= 0:
                target_event.set()
                batch = []
            else:
                batch = batch[:remaining()]
                await loop.run_in_executor(None, store.write_batch, batch)
                stats["written"] += len(batch)
                count_written(batch)
                batch = []
                if remaining() <= 0:
                    target_event.set()
        out_queue.task_done()


async def progress_printer(stats, start, total):
    while True:
        await asyncio.sleep(60)
        mins = (time.time() - start) / 60
        rate = stats["tried"] / mins if mins else 0
        print(f"  ...{stats['tried']}/{total} tried, {stats['written']} rows saved, "
              f"{len(stats['failed_links'])} failed ({rate:.0f}/min, {mins:.1f} min)")


async def main_async():
    store = Store()
    if not store.csv_is_writable():
        print("STOPPED: a CSV part is OPEN in another program (Excel?). "
              "Close it and run again.")
        return
    done = store.load_done_urls()
    print(f"Resume: {len(done)} URLs already saved, they will be skipped.")

    # v6: first argument = a links file to scrape ONLY (new sources).
    # No argument = the full discovered file, exactly as before.
    links_file = sys.argv[1] if len(sys.argv) > 1 else DISCOVERED_CSV
    print(f"Links file: {links_file}")
    with open(links_file, newline="", encoding="utf-8") as f:
        discovered = list(csv.DictReader(f))
    # v6.2 FIX: new sources are NOT in config100, so their names are
    # unknown here. The old rule ("not in PHASE1_NAMES -> browser")
    # sent every new-source link to the browser queue WITHOUT trying
    # it (batch 1: 0 links to try, 18,786 set aside). Correct rule:
    # only a KNOWN browser source goes to the browser queue; any
    # other source - old phase-1 or brand-new - is tried here first.
    # For the old pool this changes nothing (every old source is
    # either phase-1 or browser); for new-source files it fixes the
    # bug, and it keeps working for every future batch automatically.
    # (A genuinely browser-only new source is still handled: phase 1
    # tries it, fails, and it lands in the browser queue as a failure.)
    run_phase1_names = PHASE1_NAMES | {
        link["source"] for link in discovered
        if link["source"] not in BROWSER_NAMES
    }
    todo, browser_links, skipped_junk = build_todo(discovered, done, run_phase1_names)
    seen_titles = set()
    if QUICK_TEST:
        todo = todo[:QUICK_LIMIT]
        print(f"QUICK TEST mode: only {QUICK_LIMIT} links.")
    print(f"Phase 1 (async): {len(todo)} links to try, "
          f"{len(browser_links)} browser-source links set aside, "
          f"{skipped_junk} junk URLs skipped without downloading.")

    # Titles already saved count as seen, so syndicated copies are skipped.
    for path in existing_parts():
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                seen_titles.add(_title_hash(row.get("title", "")))

    queue: asyncio.Queue = asyncio.Queue()
    out_queue: asyncio.Queue = asyncio.Queue()
    stats = {"tried": 0, "written": 0, "failed": {}, "failed_links": [],
             "duplicates": 0, "initial": len(done),
             "per_source": {}, "failed_reasons": [],
             "skipped_junk": skipped_junk}
    loop = asyncio.get_running_loop()
    start = time.time()
    target_event = asyncio.Event()

    async def feeder():
        # Feed links one by one, and STOP feeding the moment the target
        # is reached - nothing beyond 100,000 is ever fetched or saved.
        for link in todo:
            if target_event.is_set():
                break
            await queue.put(link)
        for _ in range(MAX_CONCURRENT):
            await queue.put(None)

    connector = aiohttp.TCPConnector(limit=MAX_CONCURRENT,
                                     limit_per_host=PER_DOMAIN_LIMIT)
    parse_pool = ThreadPoolExecutor(max_workers=4)  # HTML parsing off the loop
    async with aiohttp.ClientSession(connector=connector, headers=HEADERS) as session:
        workers = [asyncio.create_task(worker(f"w{i}", queue, out_queue, session,
                                              parse_pool, loop, stats, seen_titles,
                                              target_event))
                   for i in range(MAX_CONCURRENT)]
        writer_task = asyncio.create_task(writer(out_queue, store, loop, stats, target_event))
        printer = asyncio.create_task(progress_printer(stats, start, len(todo)))
        feeder_task = asyncio.create_task(feeder())
        await feeder_task
        await queue.join()
        await out_queue.put(None)
        await out_queue.join()
        printer.cancel()
        await asyncio.gather(*workers, writer_task, return_exceptions=True)
    parse_pool.shutdown(wait=True)

    # Failed links AND browser-source links go to the browser phase,
    # each URL written only once even across resumed runs.
    existing_browser = set()
    if os.path.exists(BROWSER_LINKS_CSV):
        with open(BROWSER_LINKS_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                existing_browser.add(row["url"])
    new_file = not os.path.exists(BROWSER_LINKS_CSV)
    with open(BROWSER_LINKS_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["source", "url", "rss_title",
                                          "rss_author", "rss_published"])
        if new_file:
            w.writeheader()
        for link in stats["failed_links"] + browser_links:
            if link["url"] not in existing_browser:
                w.writerow(link)
                existing_browser.add(link["url"])

    # v6: failure reasons for the browser phase, in a SEPARATE file so
    # browser_links.csv never changes format and old rows stay valid.
    if stats["failed_reasons"]:
        existing_reasons = set()
        if os.path.exists(REASONS_CSV):
            with open(REASONS_CSV, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    existing_reasons.add(row["url"])
        new_reasons_file = not os.path.exists(REASONS_CSV)
        with open(REASONS_CSV, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["url", "source", "reason"])
            if new_reasons_file:
                w.writeheader()
            for r in stats["failed_reasons"]:
                if r["url"] not in existing_reasons:
                    w.writerow(r)
                    existing_reasons.add(r["url"])
        print(f"Failure reasons saved to {REASONS_CSV} "
              f"({len(stats['failed_reasons'])} this run).")

    mins = (time.time() - start) / 60
    db_count = store.db_count()
    store.close()
    total_saved = stats["initial"] + stats["written"]
    print(f"\nPhase 1 (async) finished: {stats['written']} rows saved, "
          f"{len(stats['failed_links'])} failed, {stats['duplicates']} duplicates skipped, "
          f"{stats['skipped_junk']} junk URLs skipped, "
          f"{mins:.1f} min.")
    if total_saved >= TARGET_ROWS:
        print(f"TARGET REACHED: exactly {TARGET_ROWS} articles saved. Phase 1 stops here.")
    else:
        print(f"Below target: {total_saved}/{TARGET_ROWS} saved "
              f"({TARGET_ROWS - total_saved} short). The browser phase continues "
              "from here; if it also falls short, ADD MORE SOURCES and re-run "
              "discovery - do not pad the file.")
    print("Reasons:", "; ".join(f"{k} x{v}" for k, v in sorted(stats["failed"].items())))
    # v6: per-source table, most-failed first - this is how you spot a
    # hopeless source without guessing.
    print("Per source (tried / saved / failed):")
    for name, d in sorted(stats["per_source"].items(),
                          key=lambda kv: -kv[1].get("failed", 0)):
        print(f"  {name}: {d.get('tried', 0)} tried, "
              f"{d.get('written', 0)} saved, {d.get('failed', 0)} failed")
    print(f"CSV parts now hold the rows; Postgres holds "
          f"{db_count if db_count is not None else 'nothing (CSV-only mode)'}.")
    print("Next: phase2_browser_100k.py for the browser links, "
          "then finish_fallback100.py at the very end.")


if __name__ == "__main__":
    asyncio.run(main_async())
