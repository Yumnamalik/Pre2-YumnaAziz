"""
probe_new100.py - Probe the NEW candidate sources BEFORE discovering them.

Run this FIRST, before discover_new100.py. It tests every feed in
new_sources100.py on THIS machine and prints a table: which sources
are alive, how many feed entries each returned, and how many
sitemaps each site declares. Alive sources are written to
output/new_sources_alive.json; discover_new100.py reads ONLY that
file, so dead or wrong feeds never reach discovery.

A source counts as alive if at least one of its feeds answers HTTP
200 and parses. Alive RSS does NOT guarantee open articles (that is
why phase 1 on new sources should still start with a small sample),
but a dead RSS means the source is certainly useless.

Run:  python probe_new100.py
Next: python discover_new100.py
"""
import concurrent.futures
import json
import os

import feedparser
import requests

from config100 import HEADERS, OUTPUT_DIR
from new_sources100 import NEW_SOURCES
from sitemap_topup100 import sitemap_urls_for

ALIVE_JSON = os.path.join(OUTPUT_DIR, "new_sources_alive.json")


def probe_feed(feed_url):
    try:
        r = requests.get(feed_url, headers=HEADERS, timeout=12)
        if r.status_code != 200:
            return feed_url, f"HTTP {r.status_code}", 0
        parsed = feedparser.parse(r.content)
        return feed_url, "OK", len(parsed.entries)
    except Exception as e:
        return feed_url, f"{type(e).__name__}", 0


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    jobs = []
    for src in NEW_SOURCES:
        for feed in src["feeds"]:
            jobs.append((src["name"], feed))
    print(f"Probing {len(jobs)} feeds from {len(NEW_SOURCES)} new sources...")
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        future_to_src = {pool.submit(probe_feed, feed): name
                         for name, feed in jobs}
        for future in concurrent.futures.as_completed(future_to_src):
            name = future_to_src[future]
            feed_url, status, count = future.result()
            results.setdefault(name, []).append((status, count))

    alive = []
    for src in NEW_SOURCES:
        rows = results.get(src["name"], [])
        ok = [c for s, c in rows if s == "OK"]
        total_entries = sum(ok)
        is_alive = len(ok) > 0
        try:
            sm_count = len(sitemap_urls_for(src["domain"]))
        except Exception:
            sm_count = 0
        print(f"  {src['name']}: {'ALIVE' if is_alive else 'DEAD'} "
              f"({total_entries} feed entries, {sm_count} sitemaps)")
        if is_alive:
            alive.append(src)

    with open(ALIVE_JSON, "w", encoding="utf-8") as f:
        json.dump(alive, f, indent=2)
    print(f"\nAlive new sources: {len(alive)}/{len(NEW_SOURCES)} "
          f"(saved to {ALIVE_JSON})")
    if alive:
        print("Next: python discover_new100.py")
    else:
        print("No alive new sources - discovery has nothing to do. "
              "Add more candidates to new_sources100.py and probe again.")


if __name__ == "__main__":
    main()
