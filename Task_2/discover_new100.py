"""
discover_new100.py - Discover links for NEW sources ONLY, APPEND-ONLY.

Run AFTER probe_new100.py. It reads output/new_sources_alive.json
(only probed-alive sources) and, for each one, collects RSS entries
plus a sitemap top-up to TARGET_PER_SOURCE (2,100) links per source.
There is no bonus pass in this version: new sources are capped at
2,100 links each, which keeps this run fast and predictable.

APPEND-ONLY SAFETY - this is the whole point of the file:
- The existing output/discovered_100k.csv is NEVER rebuilt from
  scratch. Its rows are read, kept in their original order, and new
  rows are appended at the end (through a temp file + replace, so a
  crash mid-write cannot lose the old file).
- output/discovered_new.csv holds ONLY truly-new URLs (never URLs
  already in the master pool), so phase 1 on that file never
  re-tries old links.
- A separate checkpoint, output/discovery_new_checkpoint.json,
  records each finished new source, so Ctrl+C + re-run resumes
  without redoing finished sources. The old discovery checkpoint
  is never touched.

Run:  python probe_new100.py   (first, once)
      python discover_new100.py
Next: python phase1_async.py output/discovered_new.csv
"""
import concurrent.futures
import csv
import json
import os

import feedparser
import requests

from config100 import (DISCOVERED_CSV, HEADERS, OUTPUT_DIR,
                       TARGET_PER_SOURCE)
from sitemap_topup100 import collect_from_sitemaps

FIELDS = ["source", "url", "rss_title", "rss_author", "rss_published"]
ALIVE_JSON = os.path.join(OUTPUT_DIR, "new_sources_alive.json")
NEW_CSV = os.path.join(OUTPUT_DIR, "discovered_new.csv")
NEW_CHECKPOINT = os.path.join(OUTPUT_DIR, "discovery_new_checkpoint.json")


def load_checkpoint():
    try:
        with open(NEW_CHECKPOINT, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_checkpoint(done):
    tmp = NEW_CHECKPOINT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(done, f, indent=2)
    os.replace(tmp, NEW_CHECKPOINT)


def read_csv_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv_rows(path, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in FIELDS})
    os.replace(tmp, path)


def fetch_feed_entries(feed_url):
    """One RSS feed -> [{url, title, author, published}]. Empty on any error."""
    try:
        r = requests.get(feed_url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return []
        out = []
        for e in feedparser.parse(r.content).entries:
            link = (e.get("link") or "").strip()
            if not link:
                continue
            out.append({"url": link, "title": e.get("title", ""),
                        "author": e.get("author", ""),
                        "published": e.get("published", "") or e.get("updated", "")})
        return out
    except Exception:
        return []


def discover_source(src, master_urls, seen_urls):
    """RSS + sitemap top-up for ONE new source. Returns its new rows."""
    name = src["name"]
    pool = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool_exec:
        for entries in pool_exec.map(fetch_feed_entries, src["feeds"]):
            for e in entries:
                url = e["url"]
                if url in pool or url in master_urls or url in seen_urls:
                    continue
                pool[url] = {"source": name, "url": url,
                             "rss_title": e["title"], "rss_author": e["author"],
                             "rss_published": e["published"]}
    rss_count = len(pool)
    if len(pool) < TARGET_PER_SOURCE:
        need = TARGET_PER_SOURCE - len(pool)
        for item in collect_from_sitemaps(src["domain"], need):
            url = item["url"]
            if url in pool or url in master_urls or url in seen_urls:
                continue
            pool[url] = {"source": name, "url": url,
                         "rss_title": item.get("rss_title", ""),
                         "rss_author": "", "rss_published": ""}
    rows = list(pool.values())
    print(f"  [new] {name}: RSS +{rss_count}, sitemap "
          f"+{len(rows) - rss_count} -> {len(rows)} new links")
    return rows


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not os.path.exists(ALIVE_JSON):
        print("No alive-sources file found. Run probe_new100.py first, "
              "then run this file again.")
        return
    with open(ALIVE_JSON, encoding="utf-8") as f:
        alive = json.load(f)
    if not alive:
        print("Probe found no alive new sources - nothing to discover. "
              "Add more candidates to new_sources100.py and probe again.")
        return

    master_rows = read_csv_rows(DISCOVERED_CSV)
    master_urls = {r["url"] for r in master_rows}
    new_rows = read_csv_rows(NEW_CSV)
    seen_urls = {r["url"] for r in new_rows}
    done = load_checkpoint()
    print(f"New-source discovery: {len(alive)} alive sources, "
          f"{len(master_rows)} links already in the master pool, "
          f"{len(new_rows)} new links already collected.")

    for src in alive:
        name = src["name"]
        if name in done:
            print(f"  [new] {name}: already done ({done[name]} links) - skipped.")
            continue
        rows = discover_source(src, master_urls, seen_urls)
        new_rows.extend(rows)
        seen_urls.update(r["url"] for r in rows)
        done[name] = len(rows)
        save_checkpoint(done)

    write_csv_rows(NEW_CSV, new_rows)
    to_add = [r for r in new_rows if r["url"] not in master_urls]
    write_csv_rows(DISCOVERED_CSV, master_rows + to_add)
    print(f"\nNew links collected: {len(new_rows)} "
          f"(saved to {NEW_CSV})")
    print(f"Master pool now: {len(master_rows) + len(to_add)} links "
          f"({len(to_add)} appended, old rows untouched).")
    print("Next: python phase1_async.py output/discovered_new.csv")


if __name__ == "__main__":
    main()
