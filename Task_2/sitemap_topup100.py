"""
sitemap_topup.py - Top up article URLs from each site's SITEMAP.

WHY THIS FILE EXISTS:
RSS feeds gave us 3,578 articles in total - their lists only hold
recent items, so 10,000 is impossible from RSS alone.

WHAT IS A SITEMAP? (simple example)
An RSS feed is like the front page of a newspaper shop: only today's
papers are on display. A sitemap is the shop's FULL REGISTER: a list
the website itself publishes of (almost) every page it has,
including older articles. Every big site keeps one, and its address
is written in a public file called robots.txt.

HOW IT WORKS HERE:
1. Read the site's robots.txt and collect its "Sitemap:" lines.
2. Open those sitemaps. Some are an INDEX (a list of more sitemaps) -
   open the most promising children (news / articles / posts / latest).
3. Collect the article URLs, throw away non-article pages
   (tags, author pages, videos, search pages...).
4. The caller (discover_big.py) adds these to the RSS results.

Sitemaps of news sites often carry the article TITLE too
(inside <news:title>) - when present, we keep it.
"""
import gzip
import re
import requests
import time
from urllib.parse import urlparse

from config100 import HEADERS

# Fallback domain list. config30.py also carries a "domain" per source;
# this copy exists so the top-up still works even if an older
# config30.py (without domains) is still in the project folder.
DOMAINS = {
    "BBC News": "bbc.com", "The Guardian": "theguardian.com", "NPR": "npr.org",
    "DW News": "dw.com", "CNN": "cnn.com", "TechCrunch": "techcrunch.com",
    "Ars Technica": "arstechnica.com", "New York Times": "nytimes.com",
    "WSJ": "wsj.com", "Bloomberg": "bloomberg.com", "France 24": "france24.com",
    "Euronews": "euronews.com", "Independent": "independent.co.uk",
    "Wired": "wired.com", "Engadget": "engadget.com", "NBC News": "nbcnews.com",
    "CBC Canada": "cbc.ca", "ABC Australia": "abc.net.au", "Dawn": "dawn.com",
    "Japan Times": "japantimes.co.jp", "Axios": "axios.com",
    "Business Insider": "businessinsider.com", "Politico": "politico.com",
    "MIT News": "news.mit.edu", "Express Tribune": "tribune.com.pk",
    "The News Intl": "thenews.com.pk", "The Conversation": "theconversation.com",
    "Business Recorder": "brecorder.com", "Time": "time.com",
    "CNA Singapore": "channelnewsasia.com",
}

# Deepened for the exact-100,000 rule: big sites keep years of
# articles in many child sitemaps, and 8 children only cover recent
# months. Opening more children costs time but buys the buffer that
# makes exactly 100,000 honestly reachable.
MAX_CHILD_SITEMAPS = 200      # per source, how many child sitemaps to open
MAX_URLS_SCANNED = 100000     # per source, stop scanning after this many URLs
CHILD_WORDS = ("news", "article", "post", "stor", "latest", "archive")

# Hang protection (added after two sources stalled a run for 5+ hours):
# a site's sitemap tree can be enormous (many indexes, each with many
# huge children), and without a time limit one source can block the
# whole discovery forever. So each source gets a strict time budget:
# when it runs out, collection stops and whatever was found so far is
# returned - the source is reported below quota honestly, never waited
# on forever. Oversized single files are skipped outright, because
# parsing a giant XML is the slowest step of all.
TIME_BUDGET_SECONDS = 600     # per source, max seconds in sitemaps (stage 2)
STAGE3_BUDGET_SECONDS = 3600  # per source, max seconds in sitemaps (stage 3:
                              # it must walk 4x deeper than stage 2, past the
                              # links stage 2 already found, so it gets more
                              # time; the cap still bounds the whole run)
MAX_CHILDREN_TOTAL = 200      # per source, max sitemap files opened
MAX_XML_BYTES = 25_000_000    # skip a single sitemap file bigger than this

SKIP_PATTERNS = ("/tag/", "/tags/", "/author/", "/authors/", "/category/",
                 "/search", "/video/", "/videos/", "/podcast", "/people/",
                 "/profile", "/topics/", "/topic/", "/gallery/", "/liveblog",
                 ".jpg", ".png", ".gif", "/sitemap", "/rss", "/feed/",
                 "/weather/", "/horoscope", "/crossword", "/puzzle")


def _get(url, timeout=15):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        if r.status_code != 200:
            return ""
        data = r.content
        if url.endswith(".gz") or data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        if len(data) > MAX_XML_BYTES:
            return ""  # oversized file: parsing it would stall the run
        return data.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _locs(xml):
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)


def _news_titles(xml):
    """News sitemaps pair each URL with a title - return {url: title}."""
    pairs = {}
    for block in re.findall(r"<url>(.*?)</url>", xml, re.S):
        m_url = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", block)
        m_title = re.search(r"<news:title>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</news:title>", block, re.S)
        if m_url:
            pairs[m_url.group(1)] = (m_title.group(1).strip() if m_title else "")
    return pairs


def looks_like_article(url, domain):
    host = urlparse(url).netloc.lower()
    if domain not in host:
        return False
    path = urlparse(url).path.lower()
    if any(p in path for p in SKIP_PATTERNS):
        return False
    parts = [p for p in path.split("/") if p]
    return len(parts) >= 2  # real articles live at least 2 levels deep


def sitemap_urls_for(domain):
    """All sitemap addresses a site declares in its robots.txt,
    plus the standard /sitemap.xml guess if it declares none."""
    found = []
    robots = _get(f"https://www.{domain}/robots.txt", timeout=10)
    for line in robots.splitlines():
        if line.lower().startswith("sitemap:"):
            u = line.split(":", 1)[1].strip()
            if u.startswith("http"):
                found.append(u)
    if not found:
        found = [f"https://www.{domain}/sitemap.xml"]
    # Prefer the promising ones first (news/article/post/latest in the name)
    found.sort(key=lambda u: 0 if any(w in u.lower() for w in CHILD_WORDS) else 1)
    return found[:12]


def collect_from_sitemaps(domain, need, budget=None):
    """Collect up to `need` article URLs (with titles when known)
    from one site's sitemaps. Returns [{url, rss_title}, ...].
    `budget` (seconds) overrides TIME_BUDGET_SECONDS; stage 3 passes
    the larger STAGE3_BUDGET_SECONDS."""
    pool = {}
    scanned = 0
    queue = list(sitemap_urls_for(domain))
    children_opened = 0
    deadline = time.monotonic() + (TIME_BUDGET_SECONDS if budget is None else budget)
    while queue and len(pool) < need and scanned < MAX_URLS_SCANNED:
        if time.monotonic() > deadline or children_opened >= MAX_CHILDREN_TOTAL:
            break  # time (or file) budget spent: return what we have so far
        sm_url = queue.pop(0)
        xml = _get(sm_url)
        if not xml:
            continue
        if "<sitemapindex" in xml[:2000]:
            kids = _locs(xml)
            kids.sort(key=lambda u: 0 if any(w in u.lower() for w in CHILD_WORDS) else 1)
            for k in kids[:MAX_CHILD_SITEMAPS]:
                if k not in queue:
                    queue.append(k)
            children_opened += 1
            continue
        titles = _news_titles(xml)
        for u in _locs(xml):
            if time.monotonic() > deadline:
                break
            scanned += 1
            if looks_like_article(u, domain) and u not in pool:
                pool[u] = titles.get(u, "")
            if len(pool) >= need or scanned >= MAX_URLS_SCANNED:
                break
    return [{"url": u, "rss_title": t} for u, t in pool.items()]
