"""
check_sources.py - Probe every source BEFORE the big run.

The first 30 sources were verified on the user's own machine.
Sources 31-70 are new candidates: their feed addresses come from
public knowledge and some may be wrong, moved or blocked from this
network. This script tests each feed quickly (in parallel) and
prints a table: which sources are alive, which feeds answered,
and how many entries each feed returned.

Run this FIRST. Delete (or comment out) the dead sources from
config100.py, or simply accept that discovery will skip them and
report zero for them - but knowing the alive count tells you
honestly whether 100,000 is reachable from the live list.
"""
import concurrent.futures

import feedparser
import requests

from config100 import SOURCES, HEADERS
from sitemap_topup100 import sitemap_urls_for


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
    jobs = []
    for src in SOURCES:
        for feed in src["feeds"]:
            jobs.append((src["name"], feed))
    print(f"Probing {len(jobs)} feeds from {len(SOURCES)} sources...")
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        future_to_src = {pool.submit(probe_feed, feed): name
                         for name, feed in jobs}
        for future in concurrent.futures.as_completed(future_to_src):
            name = future_to_src[future]
            feed_url, status, count = future.result()
            results.setdefault(name, []).append((status, count))

    alive_sources = 0
    for src in SOURCES:
        rows = results.get(src["name"], [])
        ok = [c for s, c in rows if s == "OK"]
        total_entries = sum(ok)
        alive = len(ok) > 0
        alive_sources += 1 if alive else 0
        try:
            sitemaps = sitemap_urls_for(src["domain"])
            sm_note = f"sitemaps found: {len(sitemaps)}"
        except Exception:
            sm_note = "sitemaps: unknown"
        print(f"  {src['name']}: {'ALIVE' if alive else 'DEAD'} - "
              f"{len(ok)}/{len(rows)} feeds OK, ~{total_entries} entries, {sm_note}")
    print(f"\nAlive sources: {alive_sources}/{len(SOURCES)}")


if __name__ == "__main__":
    main()
