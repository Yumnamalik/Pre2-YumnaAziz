"""
phase1_threaded.py - THE MAIN NEW THING: the threaded Phase 1 scraper.

The old way (sequential): 1 article -> wait -> 1 article -> wait...
1000 articles took about 2.5 hours. The same way for 10,000 articles
would take roughly 25 hours. That is why this file uses threading:

WHAT IS THREADING? (simple example)
A bank used to have ONE counter, so the line was very long.
Now there are 12 counters (MAX_WORKERS = 12) - 12 articles are
downloaded at the same time. Speed goes up roughly 12 times.

BUT ONE PROTECTION (the most important line in this file):
PER_DOMAIN_LIMIT = 2. At most 2 workers may touch ONE website
at the same moment. Why? If all 12 workers jump on one site at
once, the site reads it as an attack and BLOCKS us (like Bloomberg
and WSJ did before). The 12 workers spread across 30 sites:
fast, and still polite.

Two more rules:
1. Every thread has its OWN requests.Session. Threads never share
   one, otherwise they disturb each other (this is called a race condition).
2. Only ONE place writes to the CSV: the main thread. Two people
   never write in the same register at the same time.
"""
import csv
import os
import threading
import time
import concurrent.futures
from urllib.parse import urlparse

import requests

from config30 import HEADERS, MAX_WORKERS, PER_DOMAIN_LIMIT, REQUEST_TIMEOUT
from utils import extract_article, looks_blocked

FIELDS = ["source", "url", "title", "content", "published_time", "author"]

# One "gate" (Semaphore) per website: only PER_DOMAIN_LIMIT may pass at once
_domain_gates = {}
_domain_gates_lock = threading.Lock()


def _gate_for(url):
    host = urlparse(url).netloc
    with _domain_gates_lock:
        if host not in _domain_gates:
            _domain_gates[host] = threading.Semaphore(PER_DOMAIN_LIMIT)
        return _domain_gates[host]


_thread_local = threading.local()


def _session():
    """Each thread gets its own Session (its own desk) - never shared."""
    if not hasattr(_thread_local, "s"):
        _thread_local.s = requests.Session()
        _thread_local.s.headers.update(HEADERS)
    return _thread_local.s


def scrape_one(article):
    """Download and extract one article. Worker threads run this."""
    url = article["url"]
    with _gate_for(url):  # pass through this website's gate first
        try:
            r = _session().get(url, timeout=REQUEST_TIMEOUT)
        except Exception:
            return None
    if r.status_code != 200 or looks_blocked(r.text):
        return None  # failed/blocked - it will be left for the browser phase
    feed_entry = {"title": article.get("rss_title", ""),
                  "author": article.get("rss_author", ""),
                  "published": article.get("rss_published", "")}
    data = extract_article(r.text, url, article["source"], feed_entry)
    if not data.get("title"):
        return None
    return data  # utils already builds the full row: source,url,title,content,published_time,author


def load_done_urls(csv_path):
    """For resume: URLs already present in the CSV are not scraped again.
    If the program stops in the middle, running it again continues
    from where it stopped instead of starting over."""
    done = set()
    if os.path.exists(csv_path):
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done.add(row.get("url", ""))
    return done


def run_threaded(articles, csv_path):
    """Scrape a list of articles with threading, writing rows as they finish.
    Returns: (number_of_new_rows, list_of_failed_articles)"""
    if os.path.dirname(csv_path):
        os.makedirs(os.path.dirname(csv_path), exist_ok=True)  # create the output folder if missing
    done = load_done_urls(csv_path)
    todo = [a for a in articles if a["url"] not in done]
    print(f"Threaded Phase 1: total {len(articles)}, already done {len(done)}, "
          f"remaining {len(todo)} | workers={MAX_WORKERS}, per-site limit={PER_DOMAIN_LIMIT}")

    new_file = not os.path.exists(csv_path) or os.path.getsize(csv_path) == 0
    written = 0
    failed = []
    start = time.time()

    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = {pool.submit(scrape_one, a): a for a in todo}
            for i, future in enumerate(concurrent.futures.as_completed(futures), 1):
                result = future.result()
                if result:
                    writer.writerow(result)   # only the main thread writes
                    written += 1
                else:
                    failed.append(futures[future])
                if i % 200 == 0:
                    f.flush()
                    mins = (time.time() - start) / 60
                    print(f"  ...checked {i}/{len(todo)}, wrote {written} rows ({mins:.1f} min)")

    mins = (time.time() - start) / 60
    print(f"Threaded Phase 1 finished: {written} new rows, {len(failed)} failed/blocked, time {mins:.1f} min")
    return written, failed
