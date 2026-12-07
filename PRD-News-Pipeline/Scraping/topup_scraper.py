# topup_scraper.py -- v4 (Scraping)
# Top-up scrape for the SCARCE categories (energy, Market/Stock,
# health) from topic-focused sources.
#
# Why: the friend's data is also short on health and energy, so
# re-scraping is the only honest way to fill those categories.
# Target: MORE than 10,000 per category in the pool, because cleaning
# drops ~1,500 rows (duplicates) before the 50,000 minimum is met.
#
# Method: sitemap + RSS (fast, polite, no browser). Sitemaps give far
# more links than RSS feeds (CarbonBrief alone has ~17,000 article
# URLs across its sitemap index). Articles are fetched with requests
# (8 parallel workers) and parsed with BeautifulSoup (same extraction
# order as Project 1: meta tags first for time, then <time>).
#
# Category is assigned BY SOURCE (documented heuristic, used ONLY to
# balance the sample in select_balanced_50k.py -- it is NOT a final
# label; final labels come from the clusters in PRD Step 7).
#
# Output: Scraping/topup_raw.csv with the same columns as
# articles_enriched, so select_balanced_50k.py can merge it with
# --topup-csv. Run it from the project root, in .venv (it has
# feedparser / requests / BeautifulSoup from Project 1):
#   python Scraping\topup_scraper.py --per-source 5 --only energy
#      (quick test: 5 articles per energy source)
#   python Scraping\topup_scraper.py --per-source 5000 --only energy
#      (full energy run -- the big one, ~30-45 min; CarbonBrief's
#      sitemap holds ~17,000 URLs, so a big cap pays off here)
#   python Scraping\topup_scraper.py --per-source 2000 --only Market/Stock
#      (full market run)
#
# NOTE: if a run saves 0 from EVERY source, the laptop has no
# internet/DNS at that moment (NameResolutionError) -- check the
# browser and `ping oilprice.com` first, then re-run.

import argparse
import csv
import os
import time
import warnings
from concurrent.futures import ThreadPoolExecutor

import feedparser
import requests
from bs4 import BeautifulSoup
from bs4 import XMLParsedAsHTMLWarning

# Silence the XMLParsedAsHTMLWarning: a few sitemap/RSS URLs return
# XML instead of article HTML; they are skipped by the length check.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

SOURCES = [
    # ENERGY (scarce: only 2,591 in the whole 100k data).
    # CarbonBrief's sitemap index holds ~17,000 article URLs.
    {"name": "Carbon Brief",
     "rss": "https://www.carbonbrief.org/feed/",
     "sitemap": "https://www.carbonbrief.org/sitemap_index.xml",
     "category": "energy"},
    {"name": "Oilprice.com",
     "rss": "https://oilprice.com/rss/main",
     "sitemap": "https://oilprice.com/sitemap.xml",
     "category": "energy"},
    {"name": "Inside Climate News",
     "rss": "https://insideclimatenews.org/feed",
     "sitemap": "https://insideclimatenews.org/sitemap_index.xml",
     "category": "energy"},
    {"name": "Climate Home News",
     "rss": "https://www.climatechangenews.com/feed/",
     "sitemap": "https://www.climatechangenews.com/sitemap.xml",
     "category": "energy"},
    {"name": "Renewable Energy World",
     "rss": "https://www.renewableenergyworld.com/feed/",
     "sitemap": None,
     "category": "energy"},
    # HEALTH (10,557 -- just above 10k; small top-up only).
    {"name": "BBC Health",
     "rss": "https://feeds.bbci.co.uk/news/health/rss.xml",
     "sitemap": None,
     "category": "health"},
    {"name": "Guardian Health",
     "rss": "https://www.theguardian.com/society/health/rss",
     "sitemap": None,
     "category": "health"},
    {"name": "NPR Health",
     "rss": "https://feeds.npr.org/1026/rss.xml",
     "sitemap": None,
     "category": "health"},
    # MARKET / STOCK (8,201 -- below 10k).
    {"name": "Economic Times Business",
     "rss": "https://economictimes.indiatimes.com/"
            "rssfeedsdefault.cms?type=business",
     "sitemap": None,
     "category": "Market/Stock"},
    {"name": "BBC Business",
     "rss": "https://feeds.bbci.co.uk/news/business/rss.xml",
     "sitemap": None,
     "category": "Market/Stock"},
    {"name": "Moneycontrol",
     "rss": "https://www.moneycontrol.com/rss/latestnews.xml",
     "sitemap": "https://www.moneycontrol.com/sitemap.xml",
     "category": "Market/Stock"},
    {"name": "Yahoo Finance",
     "rss": "https://finance.yahoo.com/news/rssindex",
     "sitemap": None,
     "category": "Market/Stock"},
    {"name": "Investing.com",
     "rss": "https://www.investing.com/rss/news_25.rss",
     "sitemap": None,
     "category": "Market/Stock"},
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "NewsResearchBot/1.0"
}

MIN_CONTENT_CHARS = 200
MAX_WORKERS = 8
MAX_SITEMAP_CHILDREN = 20


def extract_published(soup, entry):
    """Published time: meta tags first, then <time>, then RSS date."""
    for key in ("article:published_time", "datePublished", "publish-date"):
        tag = soup.find("meta", attrs={"property": key}) or \
            soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            return tag["content"].strip()
    time_tag = soup.find("time")
    if time_tag:
        if time_tag.get("datetime"):
            return time_tag["datetime"].strip()
        if time_tag.get_text(strip=True):
            return time_tag.get_text(strip=True)
    if entry is not None:
        return getattr(entry, "published", "") or ""
    return ""


def sitemap_urls(url, limit, depth=0):
    """Collect article URLs from a sitemap (or sitemap index).

    Returns up to `limit` URLs. If the sitemap is an index (its <loc>
    entries end in .xml), child sitemaps are followed (up to
    MAX_SITEMAP_CHILDREN) until the limit is reached.
    """
    import xml.etree.ElementTree as ET

    try:
        resp = requests.get(url, headers=HEADERS, timeout=25)
        resp.raise_for_status()
    except Exception as exc:
        print(f"    sitemap failed ({exc}): {url}")
        return []
    try:
        root = ET.fromstring(resp.content)
    except Exception:
        return []
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text.strip() for e in root.findall(".//s:loc", ns)
            if e.text]
    if not locs:
        locs = [e.text.strip() for e in root.findall(".//loc")
                if e.text]
    children = [u for u in locs if u.endswith(".xml")]
    if children and depth < 1:
        urls = []
        for child in children[:MAX_SITEMAP_CHILDREN]:
            urls += sitemap_urls(child, limit - len(urls), depth + 1)
            if len(urls) >= limit:
                break
        return urls[:limit]
    return locs[:limit]


def rss_urls(rss_url, limit):
    """Article links from an RSS feed (up to `limit`)."""
    feed = feedparser.parse(rss_url)
    return [getattr(e, "link", "") for e in feed.entries[:limit]
            if getattr(e, "link", "")]


def extract_article(url):
    """Fetch one article page; return a dict or None on failure."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
    except Exception:
        return None
    time.sleep(0.5)  # polite pause (per worker)
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer",
                     "aside", "noscript"]):
        tag.decompose()
    title = ""
    og = soup.find("meta", attrs={"property": "og:title"})
    if og and og.get("content"):
        title = og["content"].strip()
    elif soup.title and soup.title.get_text(strip=True):
        title = soup.title.get_text(strip=True)
    container = soup.find("article") or soup
    paras = [p.get_text(" ", strip=True)
             for p in container.find_all("p")]
    paras = [p for p in paras if len(p) > 50]
    content = " ".join(paras)
    if len(content) < MIN_CONTENT_CHARS:
        return None
    author = ""
    meta_author = soup.find("meta", attrs={"name": "author"})
    if meta_author and meta_author.get("content"):
        author = meta_author["content"].strip()
    desc = ""
    meta_desc = soup.find("meta", attrs={"name": "description"})
    if meta_desc and meta_desc.get("content"):
        desc = meta_desc["content"].strip()
    return {"title": title, "content": content, "author": author,
            "description": desc,
            "published_time": extract_published(soup, None)}


def fetch_one(job):
    """Worker: fetch one URL, return a row dict or None."""
    url, category = job
    art = extract_article(url)
    if not art:
        return None
    return {
        "id": 0,  # numbered after collecting, to keep ids unique
        "title": art["title"],
        "content": art["content"],
        "category": category,
        "published_time": art["published_time"],
        "author": art["author"],
        "news_url": url,
        "domain": url.split("/")[2] if "://" in url else "",
    }


def main():
    parser = argparse.ArgumentParser(
        description="Top-up scrape for scarce categories (RSS + sitemap)."
    )
    parser.add_argument("--per-source", type=int, default=100,
                        help="Max articles per source (default 100).")
    parser.add_argument("--only", choices=["energy", "Market/Stock",
                                           "health"],
                        default=None,
                        help="Only scrape this category's sources.")
    parser.add_argument("--mode", choices=["rss", "sitemap", "both"],
                        default="both",
                        help="Where links come from (default both).")
    parser.add_argument("--out", default="Scraping/topup_raw.csv",
                        help="Output CSV path.")
    args = parser.parse_args()

    # Fresh output file for this run. Rows are APPENDED after each
    # source finishes (not only at the very end), and progress is
    # printed while fetching -- so stopping mid-run keeps the sources
    # already done, and the screen never looks stuck.
    cols = ["id", "title", "content", "category", "published_time",
            "author", "news_url", "domain"]
    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(args.out):
        os.remove(args.out)
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=cols).writeheader()

    rows = []
    seen_urls = set()
    stats = {}
    for src in SOURCES:
        if args.only and src["category"] != args.only:
            continue
        print(f"Source: {src['name']} ({src['category']}) ...")
        urls = []
        if args.mode in ("sitemap", "both") and src.get("sitemap"):
            sm = sitemap_urls(src["sitemap"], args.per_source)
            print(f"  sitemap gave {len(sm)} links.")
            urls += sm
        if args.mode in ("rss", "both"):
            try:
                rs = rss_urls(src["rss"], args.per_source)
            except Exception as exc:
                print(f"  feed failed ({exc})")
                rs = []
            print(f"  RSS gave {len(rs)} links.")
            urls += rs
        uniq = []
        for u in urls:
            if u not in seen_urls:
                seen_urls.add(u)
                uniq.append(u)
            if len(uniq) >= args.per_source:
                break
        print(f"  {len(uniq)} unique links to fetch.")
        jobs = [(u, src["category"]) for u in uniq]
        start = len(rows)
        got = 0
        done = 0
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            for row in pool.map(fetch_one, jobs):
                done += 1
                if done % 200 == 0 or done == len(jobs):
                    print(f"  ... fetched {done}/{len(jobs)}")
                if row:
                    row["id"] = 900000 + len(rows)
                    rows.append(row)
                    got += 1
        # Save this source's rows right away (append mode).
        with open(args.out, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=cols)
            writer.writerows(rows[start:])
        stats[src["name"]] = got
        print(f"  saved {got} articles.")

    print(f"\nTotal saved: {len(rows)} rows -> {args.out}")
    for name, count in stats.items():
        print(f"  {name}: {count}")
    print("Done.")


if __name__ == "__main__":
    main()
