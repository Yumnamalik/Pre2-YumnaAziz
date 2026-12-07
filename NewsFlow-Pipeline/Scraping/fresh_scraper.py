# fresh_scraper.py -- v3 (Scraping)
# FRESH scrape for the PRD project (trainer direction, 2026-11-28):
# scrape everything from scratch -- do NOT reuse the old Postgres
# data. Target ~70,000 rows (not 50,000), because cleaning drops
# rows (duplicates, short, non-English) and the final set must stay
# above the 50,000 minimum.
#
# STORAGE -- DATABASE (her decision, 2026-11-28): the fresh scrape
# goes into Postgres table `articles_prd_fresh`, SEPARATE from the
# old data. The old tables (articles, articles_enriched, ...) are
# NEVER touched by this script. A CSV backup is still written
# (Scraping/fresh_raw.csv) in case the DB run is interrupted.
# Needs PGPASSWORD in the terminal (same as the selection script).
# RESUME (v3): if the table already has rows (test run, or a run
# stopped halfway), the scraper skips those URLs, continues each
# category's count, and continues id numbering after the highest
# saved id -- so re-running never duplicates rows or double-counts
# the quota.
#
# BALANCE FROM THE START (the old mistake was a 6x politics-heavy
# mix): every category has its own QUOTA (~14,000 each) and its own
# SECTION feeds, so no category can swallow the others. Category is
# assigned BY SECTION FEED (BBC Politics RSS -> politics), never by
# whole site -- a general site publishes all categories.
#
# ALL COLUMNS (PRD Step 1 fields): Title, Source, Origin, Content,
# Time, Author, Description. Description comes from the article's
# <meta name="description"> tag (or og:description as fallback).
# (Past mistakes fixed here: the top-up scraper extracted the
# description but never saved it, and the selection script then
# blanked it with "".)
#
# Method: RSS + sitemap, threaded (8 workers), no browser.
# Sitemaps are found the proven way (from the 100k project): read
# the site's robots.txt for its Sitemap: lines, fall back to
# /sitemap.xml. RSS alone gives only dozens per feed; sitemaps give
# the thousands needed for a 14,000-per-category quota.
# Guarded sites (NYT / WSJ / Bloomberg) are EXCLUDED -- the fast
# scraper cannot get past their guards; the old browser phase did,
# but it is far too slow for a fresh 70k in the remaining days.
#
# Ids: a DIFFERENT base per category (energy 900000, health 910000,
# Market/Stock 920000, politics 930000, Technology 940000), so two
# files/runs can never share an id again (the 35-id collision of
# 2026-11-28 came from every run numbering from 900000).
#
# Output: DB table articles_prd_fresh + Scraping/fresh_raw.csv.
# The selection step (v7) then reads the DB table, filters it
# (language, short, duplicates) and writes
# Scraper_Data/scrapped_data.csv, KEEPING the description column.
#
# Run from the project root, in .venv (feedparser / requests /
# BeautifulSoup live there):
#   $env:PGPASSWORD = "apna_postgres_password_yahan_likhein"
#   python Scraping\fresh_scraper.py --per-category 5 --only energy
#      (quick test: 5 articles per energy source)
#   python Scraping\fresh_scraper.py --per-category 14000
#      (full run -- several hours; progress prints per source, and
#      rows are saved after EACH source, so stopping keeps what
#      is already done)
#   python Scraping\fresh_scraper.py --per-category 14000 --no-db
#      (CSV only, no database -- only if the DB is down)

import argparse
import csv
import os
import re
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

# Per-category id bases -- never reuse a base across categories.
ID_BASES = {
    "energy": 900000,
    "health": 910000,
    "Market/Stock": 920000,
    "politics": 930000,
    "Technology": 940000,
}

# SOURCES: one entry per SECTION feed. "rss" is a list (a source can
# have several feeds). "sitemap" is an explicit sitemap URL or None
# (then sitemaps are discovered from the domain's robots.txt).
# "url_filter": only sitemap URLs containing this substring count
# for the category (general sites mix all sections in one sitemap).
# RSS links need no filter -- the feed itself defines the category.
SOURCES = [
    # ---- politics ----
    {"name": "BBC Politics",
     "domain": "bbc.com",
     "rss": ["https://feeds.bbci.co.uk/news/politics/rss.xml"],
     "sitemap": None, "url_filter": "/news/politics/",
     "category": "politics"},
    {"name": "Guardian Politics",
     "domain": "theguardian.com",
     "rss": ["https://www.theguardian.com/politics/rss"],
     "sitemap": None, "url_filter": "/politics/",
     "category": "politics"},
    {"name": "Politico",
     "domain": "politico.com",
     "rss": ["https://rss.politico.com/politics-news.xml"],
     "sitemap": None, "url_filter": None,
     "category": "politics"},
    {"name": "The Hill",
     "domain": "thehill.com",
     "rss": ["https://thehill.com/rss/"],
     "sitemap": None, "url_filter": None,
     "category": "politics"},
    {"name": "DW World",
     "domain": "dw.com",
     "rss": ["https://rss.dw.com/rdf/rss-en-world"],
     "sitemap": None, "url_filter": None,
     "category": "politics"},
    # ---- Technology ----
    {"name": "BBC Technology",
     "domain": "bbc.com",
     "rss": ["https://feeds.bbci.co.uk/news/technology/rss.xml"],
     "sitemap": None, "url_filter": "/news/technology/",
     "category": "Technology"},
    {"name": "Guardian Technology",
     "domain": "theguardian.com",
     "rss": ["https://www.theguardian.com/technology/rss"],
     "sitemap": None, "url_filter": "/technology/",
     "category": "Technology"},
    {"name": "TechCrunch",
     "domain": "techcrunch.com",
     "rss": ["https://techcrunch.com/feed/"],
     "sitemap": None, "url_filter": None,
     "category": "Technology"},
    {"name": "Ars Technica",
     "domain": "arstechnica.com",
     "rss": ["https://feeds.arstechnica.com/arstechnica/index",
             "https://feeds.arstechnica.com/arstechnica/technology-lab"],
     "sitemap": None, "url_filter": None,
     "category": "Technology"},
    {"name": "Wired",
     "domain": "wired.com",
     "rss": ["https://www.wired.com/feed/rss"],
     "sitemap": None, "url_filter": None,
     "category": "Technology"},
    {"name": "Engadget",
     "domain": "engadget.com",
     "rss": ["https://www.engadget.com/rss.xml"],
     "sitemap": None, "url_filter": None,
     "category": "Technology"},
    {"name": "The Verge",
     "domain": "theverge.com",
     "rss": ["https://www.theverge.com/rss/index.xml"],
     "sitemap": None, "url_filter": None,
     "category": "Technology"},
    {"name": "MIT News",
     "domain": "news.mit.edu",
     "rss": ["https://news.mit.edu/rss/feed"],
     "sitemap": None, "url_filter": None,
     "category": "Technology"},
    # ---- health ----
    {"name": "BBC Health",
     "domain": "bbc.com",
     "rss": ["https://feeds.bbci.co.uk/news/health/rss.xml"],
     "sitemap": None, "url_filter": "/news/health/",
     "category": "health"},
    {"name": "Guardian Health",
     "domain": "theguardian.com",
     "rss": ["https://www.theguardian.com/society/health/rss"],
     "sitemap": None, "url_filter": "/society/",
     "category": "health"},
    {"name": "NPR Health",
     "domain": "npr.org",
     "rss": ["https://feeds.npr.org/1026/rss.xml"],
     "sitemap": None, "url_filter": None,
     "category": "health"},
    # ---- energy (proven in the 27 Nov top-up) ----
    {"name": "Carbon Brief",
     "domain": "carbonbrief.org",
     "rss": ["https://www.carbonbrief.org/feed/"],
     "sitemap": "https://www.carbonbrief.org/sitemap_index.xml",
     "url_filter": None,
     "category": "energy"},
    {"name": "Oilprice.com",
     "domain": "oilprice.com",
     "rss": ["https://oilprice.com/rss/main"],
     "sitemap": "https://oilprice.com/sitemap.xml",
     "url_filter": None,
     "category": "energy"},
    {"name": "Inside Climate News",
     "domain": "insideclimatenews.org",
     "rss": ["https://insideclimatenews.org/feed"],
     "sitemap": "https://insideclimatenews.org/sitemap_index.xml",
     "url_filter": None,
     "category": "energy"},
    {"name": "Climate Home News",
     "domain": "climatechangenews.com",
     "rss": ["https://www.climatechangenews.com/feed/"],
     "sitemap": "https://www.climatechangenews.com/sitemap.xml",
     "url_filter": None,
     "category": "energy"},
    {"name": "Renewable Energy World",
     "domain": "renewableenergyworld.com",
     "rss": ["https://www.renewableenergyworld.com/feed/"],
     "sitemap": None, "url_filter": None,
     "category": "energy"},
    # ---- Market / Stock ----
    {"name": "BBC Business",
     "domain": "bbc.com",
     "rss": ["https://feeds.bbci.co.uk/news/business/rss.xml"],
     "sitemap": None, "url_filter": "/news/business/",
     "category": "Market/Stock"},
    {"name": "Guardian Business",
     "domain": "theguardian.com",
     "rss": ["https://www.theguardian.com/business/rss"],
     "sitemap": None, "url_filter": "/business/",
     "category": "Market/Stock"},
    {"name": "CNBC",
     "domain": "cnbc.com",
     "rss": ["https://www.cnbc.com/id/100003114/device/rss/rss.html"],
     "sitemap": None, "url_filter": None,
     "category": "Market/Stock"},
    {"name": "MarketWatch",
     "domain": "marketwatch.com",
     "rss": ["https://www.marketwatch.com/rss"],
     "sitemap": None, "url_filter": None,
     "category": "Market/Stock"},
    {"name": "Business Insider",
     "domain": "businessinsider.com",
     "rss": ["https://www.businessinsider.com/rss"],
     "sitemap": None, "url_filter": None,
     "category": "Market/Stock"},
    {"name": "Economic Times Business",
     "domain": "economictimes.indiatimes.com",
     "rss": ["https://economictimes.indiatimes.com/"
            "rssfeedsdefault.cms?type=business"],
     "sitemap": None, "url_filter": None,
     "category": "Market/Stock"},
    {"name": "Moneycontrol",
     "domain": "moneycontrol.com",
     "rss": ["https://www.moneycontrol.com/rss/latestnews.xml"],
     "sitemap": "https://www.moneycontrol.com/sitemap.xml",
     "url_filter": None,
     "category": "Market/Stock"},
    {"name": "Yahoo Finance",
     "domain": "finance.yahoo.com",
     "rss": ["https://finance.yahoo.com/news/rssindex"],
     "sitemap": None, "url_filter": None,
     "category": "Market/Stock"},
    {"name": "Investing.com",
     "domain": "investing.com",
     "rss": ["https://www.investing.com/rss/news_25.rss"],
     "sitemap": None, "url_filter": None,
     "category": "Market/Stock"},
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "NewsResearchBot/1.0"
}

MIN_CONTENT_CHARS = 200
MAX_WORKERS = 8
MAX_SITEMAP_CHILDREN = 100

_robots_cache = {}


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


def sitemap_urls_for(domain):
    """Sitemap URLs a site declares in its robots.txt (proven method
    from the 100k project's sitemap_topup100.py), else the standard
    /sitemap.xml guess. Cached per domain."""
    if domain in _robots_cache:
        return _robots_cache[domain]
    found = []
    for host in (f"https://www.{domain}/robots.txt",
                 f"https://{domain}/robots.txt"):
        try:
            resp = requests.get(host, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            for line in resp.text.splitlines():
                if line.lower().startswith("sitemap:"):
                    url = line.split(":", 1)[1].strip()
                    if url and url not in found:
                        found.append(url)
            if found:
                break
        except Exception:
            continue
    if not found:
        found = [f"https://www.{domain}/sitemap.xml"]
    _robots_cache[domain] = found
    return found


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
    if not desc:
        # Fallback: many sites only set og:description.
        og_desc = soup.find("meta",
                            attrs={"property": "og:description"})
        if og_desc and og_desc.get("content"):
            desc = og_desc["content"].strip()
    return {"title": title, "content": content, "author": author,
            "description": desc,
            "published_time": extract_published(soup, None)}


TABLE_NAME = "articles_prd_fresh"


def db_connect():
    """Connect to Postgres (PGPASSWORD env). Fail FAST with a clear
    message if psycopg2 is missing or the password is not set --
    better to stop now than to scrape for hours and find out the
    DB never got the data."""
    try:
        import psycopg2
    except ImportError:
        raise SystemExit(
            "psycopg2 nahi mila (.venv mein install nahi hai).\n"
            "Pehle ye chalayein: python -m pip install psycopg2-binary\n"
            "Phir scraper dobara chalayein.")
    try:
        password = os.environ["PGPASSWORD"]
    except KeyError:
        raise SystemExit(
            "PGPASSWORD set nahi hai (nayi terminal mein env var "
            "khatam ho jata hai).\n"
            "Pehle ye chalayein:\n"
            '  $env:PGPASSWORD = "apna_postgres_password_yahan_likhein"\n'
            "Phir scraper dobara chalayein.")
    try:
        import psycopg2
        conn = psycopg2.connect(
            dbname=os.environ.get("PGDATABASE", "newsdb"),
            user=os.environ.get("PGUSER", "postgres"),
            password=password,
            host=os.environ.get("PGHOST", "localhost"),
            port=os.environ.get("PGPORT", "5432"))
    except Exception as exc:
        raise SystemExit(f"Database connect nahi ho saka: {exc}")
    return conn


def db_create_table(conn):
    """New table ONLY for the fresh PRD scrape. Old tables
    (articles, articles_enriched, ...) are never touched."""
    sql = f"""
        CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
            id INTEGER PRIMARY KEY,
            title TEXT,
            source TEXT,
            origin TEXT UNIQUE,
            content TEXT,
            published_time TEXT,
            author TEXT,
            description TEXT,
            category TEXT
        )
    """
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def db_insert_rows(conn, rows):
    """Insert one source's rows. ON CONFLICT DO NOTHING: re-running
    the scraper never duplicates rows (same id or same URL)."""
    sql = f"""
        INSERT INTO {TABLE_NAME}
            (id, title, source, origin, content, published_time,
             author, description, category)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT DO NOTHING
    """
    with conn.cursor() as cur:
        cur.executemany(sql, [
            (r["id"], r["title"], r["domain"], r["news_url"],
             r["content"], r["published_time"], r["author"],
             r["description"], r["category"])
            for r in rows])
        inserted = cur.rowcount
    conn.commit()
    return inserted


def db_load_state(conn):
    """Resume state from the table: which URLs are already saved,
    how many rows each category already has, and the next free id
    per category. Without this, a re-run would re-fetch the same
    URLs, re-use the same ids, and count them twice towards the
    quota (the DB would skip them, the CSV would duplicate them).
    Returns (seen_urls, per_cat_count, per_cat_next_id)."""
    seen_urls = set()
    per_cat_count = {c: 0 for c in ID_BASES}
    per_cat_next_id = dict(ID_BASES)
    with conn.cursor() as cur:
        cur.execute(f"SELECT id, origin, category FROM {TABLE_NAME}")
        for row_id, origin, cat in cur.fetchall():
            if origin:
                seen_urls.add(origin)
            if cat in per_cat_count:
                per_cat_count[cat] += 1
                if row_id is not None and row_id >= per_cat_next_id[cat]:
                    per_cat_next_id[cat] = row_id + 1
    return seen_urls, per_cat_count, per_cat_next_id


def fetch_one(job):
    """Worker: fetch one URL, return a row dict or None."""
    url, category, source = job
    art = extract_article(url)
    if not art:
        return None
    return {
        "id": 0,  # numbered per category after collecting
        "title": art["title"],
        "content": art["content"],
        "category": category,
        "published_time": art["published_time"],
        "author": art["author"],
        "description": art["description"],
        "news_url": url,
        "domain": source,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Fresh scrape for the PRD project (RSS + sitemap, "
                    "balanced per-category quotas, all columns).")
    parser.add_argument("--per-category", type=int, default=14000,
                        help="Max articles per category (default "
                             "14000; 5 categories = 70,000).")
    parser.add_argument("--only", choices=["energy", "Market/Stock",
                                           "health", "politics",
                                           "Technology"],
                        default=None,
                        help="Only scrape this category's sources.")
    parser.add_argument("--mode", choices=["rss", "sitemap", "both"],
                        default="both",
                        help="Where links come from (default both).")
    parser.add_argument("--out", default="Scraping/fresh_raw.csv",
                        help="Output CSV path.")
    parser.add_argument("--db", dest="db", action="store_true",
                        default=True,
                        help="Also save to Postgres table "
                             "articles_prd_fresh (default on).")
    parser.add_argument("--no-db", dest="db", action="store_false",
                        help="CSV only, no database.")
    args = parser.parse_args()

    # Database first (fail fast): if the DB cannot be reached, stop
    # NOW instead of after hours of scraping.
    conn = None
    if args.db:
        conn = db_connect()
        db_create_table(conn)
        print(f"Database ready: table {TABLE_NAME} "
              f"(old data is NOT touched).")

    # Fresh output file for this run. Rows are APPENDED after each
    # source finishes (not only at the very end), and progress is
    # printed while fetching -- so stopping mid-run keeps the sources
    # already done, and the screen never looks stuck.
    cols = ["id", "title", "source", "origin", "content",
            "published_time", "author", "description", "category"]
    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(args.out):
        os.remove(args.out)
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=cols).writeheader()

    rows = []
    if conn is not None:
        # Resume: skip URLs already in the table, continue each
        # category's count and id numbering from where it stopped.
        seen_urls, per_cat_count, per_cat_next_id = db_load_state(conn)
        already = sum(per_cat_count.values())
        print(f"Resuming: table already has {already} rows "
              f"({', '.join(f'{c}: {per_cat_count[c]}' for c in ID_BASES)}).")
    else:
        seen_urls = set()
        per_cat_count = {c: 0 for c in ID_BASES}
        per_cat_next_id = dict(ID_BASES)
    stats = {}
    for src in SOURCES:
        cat = src["category"]
        if args.only and cat != args.only:
            continue
        if per_cat_count[cat] >= args.per_category:
            print(f"Source: {src['name']} ({cat}) -- quota already "
                  f"met, skipped.")
            continue
        print(f"Source: {src['name']} ({cat}) ...")
        rss_links = []
        sm_links = []
        need = args.per_category - per_cat_count[cat]
        if args.mode in ("sitemap", "both"):
            sm_urls = []
            if src.get("sitemap"):
                sm_urls = [src["sitemap"]]
            else:
                sm_urls = sitemap_urls_for(src["domain"])
            # Collect extra sitemap links when a URL filter is set:
            # the filter drops most of a general site's sitemap.
            sm_limit = need * 5 if src.get("url_filter") else need * 2
            for sm in sm_urls:
                got = sitemap_urls(sm, sm_limit)
                print(f"  sitemap gave {len(got)} links: {sm}")
                sm_links += got
                if len(sm_links) >= sm_limit:
                    break
        if args.mode in ("rss", "both"):
            for feed in src["rss"]:
                try:
                    rs = rss_urls(feed, need)
                except Exception as exc:
                    print(f"  feed failed ({exc})")
                    rs = []
                print(f"  RSS gave {len(rs)} links.")
                rss_links += rs
        # RSS links need no filter (the feed itself is the
        # category). Sitemap links from a GENERAL site are mixed,
        # so the url_filter applies to them only.
        if src.get("url_filter"):
            before = len(sm_links)
            sm_links = [u for u in sm_links
                        if src["url_filter"] in u]
            print(f"  url filter kept {len(sm_links)}/{before} "
                  f"sitemap links.")
        # Deduplicate (globally -- the same article can appear in
        # two feeds), keep this category's remaining quota.
        uniq = []
        for u in rss_links + sm_links:
            if u in seen_urls:
                continue
            seen_urls.add(u)
            uniq.append(u)
            if len(uniq) >= need:
                break
        print(f"  {len(uniq)} unique links to fetch.")
        jobs = [(u, cat, src["domain"]) for u in uniq]
        start = len(rows)
        got = 0
        done = 0
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            for row in pool.map(fetch_one, jobs):
                done += 1
                if done % 200 == 0 or done == len(jobs):
                    print(f"  ... fetched {done}/{len(jobs)}")
                if row:
                    row["id"] = per_cat_next_id[cat]
                    per_cat_next_id[cat] += 1
                    rows.append(row)
                    per_cat_count[cat] += 1
                    got += 1
        # Save this source's rows right away (append mode).
        with open(args.out, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=cols)
            for row in rows[start:]:
                writer.writerow({
                    "id": row["id"], "title": row["title"],
                    "source": row["domain"], "origin": row["news_url"],
                    "content": row["content"],
                    "published_time": row["published_time"],
                    "author": row["author"],
                    "description": row["description"],
                    "category": row["category"],
                })
        if conn is not None:
            inserted = db_insert_rows(conn, rows[start:])
            print(f"  saved {inserted} new rows to DB table "
                  f"{TABLE_NAME}.")
        stats[src["name"]] = got
        print(f"  saved {got} articles. "
              f"Category {cat} total: {per_cat_count[cat]}.")

    if conn is not None:
        conn.close()
    print(f"\nTotal saved: {len(rows)} rows -> {args.out}")
    if conn is not None:
        print(f"  (and into DB table {TABLE_NAME})")
    for cat in ID_BASES:
        print(f"  {cat}: {per_cat_count[cat]}")
    for name, count in stats.items():
        print(f"  {name}: {count}")
    print("Done.")


if __name__ == "__main__":
    main()
