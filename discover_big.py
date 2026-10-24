"""
discover_big.py - Find article URLs for all 30 sources.

STAGE 1 - RSS (threading): all ~127 feeds are fetched in parallel.
STAGE 2 - SITEMAP TOP-UP (only in full mode): RSS alone reached
3,578 articles - not enough for 10,000. So every source that is
still below its quota is topped up from its own SITEMAP (the site's
full register of pages - see sitemap_topup.py).
STAGE 3 - BONUS PASS: if the total is still below 10,000, sources
with big sitemap pools may give MORE than the per-source quota
(cap 1,500 per source), until the total reaches the target
or every pool is empty. A source may end above 334 - that is fine,
the real target is the TOTAL of 10,000.
"""
import concurrent.futures
import feedparser
import requests

from config30 import SOURCES, HEADERS, TARGET_PER_SOURCE, TOTAL_TARGET
from sitemap_topup import collect_from_sitemaps, DOMAINS

BONUS_CAP = 1500  # one source may give at most this many in the bonus pass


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
    print(f"Discovery stage 1 (RSS): reading {len(all_jobs)} feeds in parallel (threading)...")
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
    """Stage 2/3 helper for one source: collect sitemap URLs it still needs."""
    src, current_urls, want = args
    domain = src.get("domain") or DOMAINS[src["name"]]  # fallback if config30 is an older copy
    found = collect_from_sitemaps(domain, want + len(current_urls))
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

    full_mode = limit_per_source >= 100  # quick tests (limit 5) skip the slow stages
    if full_mode:
        # ---- Stage 2: top up every source to its quota from its sitemap
        jobs = []
        for src in SOURCES:
            missing = limit_per_source - len(result[src["name"]])
            if missing > 0:
                jobs.append((src, set(result[src["name"]][i]["url"] for i in range(len(result[src["name"]]))), missing))
        if jobs:
            print(f"Discovery stage 2 (sitemaps): topping up {len(jobs)} sources to {limit_per_source}...")
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                for name, added in pool.map(_topup_one, jobs):
                    result[name].extend(added)
                    total += len(added)

        # ---- Stage 3: bonus pass until TOTAL_TARGET is reached
        if total < TOTAL_TARGET:
            print(f"Discovery stage 3 (bonus): total is {total}, target {TOTAL_TARGET} - "
                  f"asking the big sitemap pools for more (cap {BONUS_CAP} per source)...")
            jobs = []
            for src in SOURCES:
                room = BONUS_CAP - len(result[src["name"]])
                if room > 0:
                    jobs.append((src, {a["url"] for a in result[src["name"]]}, room))
            jobs.sort(key=lambda j: -j[2])
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                for name, added in pool.map(_topup_one, jobs):
                    take = added[:max(0, TOTAL_TARGET - total)]
                    result[name].extend(take)
                    total += len(take)
                    if total >= TOTAL_TARGET:
                        break

    for src in SOURCES:
        n = len(result[src["name"]])
        flag = "" if n >= limit_per_source else "  <-- below quota (real ceiling of RSS + sitemap)"
        print(f"  {src['name']}: {n}{flag}")
    print(f"Discovery total: {total}")
    return result


if __name__ == "__main__":
    discover_all()
