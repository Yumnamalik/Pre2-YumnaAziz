"""
discover_100k.py - Find article URLs for all 58 sources (SCRAPING ONLY).

No news APIs, no aggregators - only each source's own RSS feeds and
its own sitemap, exactly like Projects 1 and 2. That is the trainer's
rule for this task, so discovery is: RSS -> sitemap top-up -> bonus.

STAGE 1 - RSS (threading): every feed of every source, in parallel.
STAGE 2 - SITEMAP TOP-UP: every source still below its quota is topped
  up from its own sitemap (the site's full register of pages).
STAGE 3 - BONUS PASS: sources with big sitemap pools may give MORE
  than the quota (cap BONUS_CAP each) until TOTAL_TARGET is reached.

CRASH SAFETY (added after a laptop shutdown lost an overnight run):
- Every source that FINISHES stage 2 is saved immediately to
  output/discovery_checkpoint.json. If the run dies (shutdown,
  power cut, crash), re-running discovery SKIPS those sources and
  only tops up the ones still missing - the long stage 2 is never
  repeated from zero.
- output/discovered_100k.csv is also rewritten after EACH stage, so
  partial progress is always visible on disk.
- For a completely fresh run, delete output/discovery_checkpoint.json
  and output/discovered_100k.csv first.

OUTPUT: output/discovered_100k.csv (every link with its RSS data).
If the total lands below 100,000, that is reported honestly - add
more sources to config100.py and re-run; Phase 1's resume means
already-scraped URLs are never done twice.
"""
import concurrent.futures
import csv
import json
import os

import feedparser
import requests

from config100 import (SOURCES, HEADERS, TARGET_PER_SOURCE, DISCOVERY_TARGET,
                       BONUS_CAP, DISCOVERED_CSV, OUTPUT_DIR)
from sitemap_topup100 import collect_from_sitemaps, STAGE3_BUDGET_SECONDS

FIELDS = ["source", "url", "rss_title", "rss_author", "rss_published"]


def _checkpoint_path():
    """Where finished stage-2 sources are saved (computed live so tests
    can point OUTPUT_DIR elsewhere)."""
    return os.path.join(OUTPUT_DIR, "discovery_checkpoint.json")


def load_checkpoint():
    """Return {source_name: [row, ...]} for sources that already
    finished stage 2 in an earlier run, or {} if there is none."""
    path = _checkpoint_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if isinstance(v, list)}
    except Exception:
        pass
    return {}


def save_checkpoint(done):
    """Save finished stage-2 sources (name -> rows) to disk at once,
    so a crash right after this line loses nothing."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    tmp = _checkpoint_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(done, f, ensure_ascii=False)
    os.replace(tmp, _checkpoint_path())


def write_csv(result):
    """Write the current pools to discovered_100k.csv (all sources)."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(DISCOVERED_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for src in SOURCES:
            for row in result.get(src["name"], []):
                w.writerow(row)


def fetch_one_feed(feed_url):
    """Download one RSS feed and return its article entries."""
    try:
        r = requests.get(feed_url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return []
        parsed = feedparser.parse(r.content)
        return [(e.get("title", ""), e.get("link", ""),
                 e.get("author", ""), e.get("published", ""))
                for e in parsed.entries if e.get("link")]
    except Exception:
        return []


def _rss_stage():
    """Stage 1: fetch every feed of every source in parallel."""
    all_jobs = []
    for src in SOURCES:
        for feed in src["feeds"]:
            all_jobs.append((src["name"], feed))
    pools = {src["name"]: {} for src in SOURCES}
    print(f"Discovery stage 1 (RSS): reading {len(all_jobs)} feeds in parallel...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        future_to_source = {pool.submit(fetch_one_feed, feed): name
                            for name, feed in all_jobs}
        for future in concurrent.futures.as_completed(future_to_source):
            name = future_to_source[future]
            for title, link, author, published in future.result():
                pools[name][link] = {
                    "source": name, "url": link, "rss_title": title,
                    "rss_author": author, "rss_published": published,
                }
    return pools


def _topup_one(args):
    """Stage 2/3 helper for one source: collect sitemap URLs it still needs.
    args is (src, current_urls, want) or (src, current_urls, want, budget);
    stage 3 passes the larger budget because it must walk past everything
    stage 2 already found."""
    if len(args) == 4:
        src, current_urls, want, budget = args
    else:
        src, current_urls, want, budget = args[0], args[1], args[2], None
    found = collect_from_sitemaps(src["domain"], want + len(current_urls),
                                  budget=budget)
    added = []
    for item in found:
        if item["url"] not in current_urls:
            added.append({"source": src["name"], "url": item["url"],
                          "rss_title": item.get("rss_title", ""),
                          "rss_author": "", "rss_published": ""})
        if len(added) >= want:
            break
    return src["name"], added


def discover_all(limit_per_source=TARGET_PER_SOURCE):
    """Full discovery. Returns {source_name: [article-dict, ...]}."""
    pools = _rss_stage()
    result = {}
    total = 0
    for src in SOURCES:
        take = list(pools[src["name"]].values())[:limit_per_source]
        result[src["name"]] = take
        total += len(take)
    write_csv(result)  # stage 1 progress is on disk even if stage 2 dies

    full_mode = limit_per_source >= 100  # quick tests (limit 5) skip the slow stages
    if full_mode:
        done = load_checkpoint()
        # Only trust checkpoint rows for sources still in the config.
        done = {k: v for k, v in done.items()
                if k in {s["name"] for s in SOURCES}}
        if done:
            print(f"Resuming from checkpoint: {len(done)} source(s) already "
                  f"topped up in an earlier run - they will be skipped. "
                  f"(Delete {os.path.basename(_checkpoint_path())} for a fresh run.)")
            for name, rows in done.items():
                total -= len(result[name])
                result[name] = rows
                total += len(rows)

        jobs = []
        for src in SOURCES:
            if src["name"] in done:
                continue
            missing = limit_per_source - len(result[src["name"]])
            if missing > 0:
                jobs.append((src, {a["url"] for a in result[src["name"]]}, missing))
        if jobs:
            print(f"Discovery stage 2 (sitemaps): topping up {len(jobs)} sources "
                  f"to {limit_per_source}... (progress prints per source)")
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                future_to_name = {pool.submit(_topup_one, job): job[0]["name"]
                                  for job in jobs}
                for future in concurrent.futures.as_completed(future_to_name):
                    name, added = future.result()
                    result[name].extend(added)
                    total += len(added)
                    done[name] = result[name]
                    save_checkpoint(done)  # this source is safe now
                    print(f"  [stage 2] {name}: +{len(added)} -> "
                          f"{len(result[name])} links")
            write_csv(result)  # stage 2 progress is on disk

        if total < DISCOVERY_TARGET:
            print(f"Discovery stage 3 (bonus): total is {total}, buffer target {DISCOVERY_TARGET} - "
                  f"asking the big sitemap pools for more (cap {BONUS_CAP} per source)...")
            jobs = []
            for src in SOURCES:
                room = BONUS_CAP - len(result[src["name"]])
                if room > 0:
                    jobs.append((src, {a["url"] for a in result[src["name"]]},
                                 room, STAGE3_BUDGET_SECONDS))
            jobs.sort(key=lambda j: -j[2])
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                future_to_name = {pool.submit(_topup_one, job): job[0]["name"]
                                  for job in jobs}
                for future in concurrent.futures.as_completed(future_to_name):
                    name, added = future.result()
                    take = added[:max(0, DISCOVERY_TARGET - total)]
                    result[name].extend(take)
                    total += len(take)
                    print(f"  [stage 3] {name}: +{len(take)} -> "
                          f"{len(result[name])} links (total {total})")
                    if total >= DISCOVERY_TARGET:
                        break

    for src in SOURCES:
        n = len(result[src["name"]])
        flag = "" if n >= limit_per_source else "  <-- below quota (real ceiling)"
        print(f"  {src['name']}: {n}{flag}")
    print(f"Discovery total: {total}")
    if total < 100000:
        print(f"WARNING: even the candidate pool is below 100,000. Add more alive "
              "sources to config100.py and re-run discovery BEFORE scraping - "
              "scraping cannot honestly reach 100,000 from fewer links than that.")
    elif total < DISCOVERY_TARGET:
        print(f"NOTE: buffer is {DISCOVERY_TARGET - total} short of {DISCOVERY_TARGET}, "
              "but the pool is above 100,000, so scraping can still reach exactly "
              "100,000 if failures stay below the buffer. If scraping stalls "
              "below 100,000, add more sources and re-run discovery (resume "
              "means already-scraped URLs are never repeated).")

    write_csv(result)
    print(f"Saved: {DISCOVERED_CSV}")
    return result


if __name__ == "__main__":
    discover_all()
