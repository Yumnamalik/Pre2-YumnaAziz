"""
check_zero_sources.py - Why do 5 sources always return 0 in discovery?

Discovery only prints the count. This small test talks to each
problem feed ONE BY ONE (no threading, slowly) and prints the
real reason: the HTTP status code, or the exact connection error.

Reading the result:
- HTTP 200 but 0 entries  -> the feed answered but gave no articles
- HTTP 403 / 401          -> the site refused us (blocked / paywall)
- HTTP 404                -> wrong feed address
- Timeout / ConnectionError / ConnectionReset -> the site or the
  network path never answered (like Al Jazeera in project 1)

Run:  python check_zero_sources.py
"""
import feedparser
import requests

from config30 import HEADERS

PROBLEM_FEEDS = [
    ("Hacker News", "https://news.ycombinator.com/rss"),
    ("ABC News US", "https://feeds.abcnews.com/abcnews/topstories"),
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("Times of India", "https://timesofindia.indiatimes.com/rssfeedstopstories.cms"),
    ("Arab News", "https://www.arabnews.com/rss.xml"),
    ("Straits Times", "https://www.straitstimes.com/news/singapore/rss.xml"),
]

for name, url in PROBLEM_FEEDS:
    print(f"\n--- {name} ---")
    print(f"Feed: {url}")
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        print(f"HTTP status: {r.status_code}")
        print(f"Answer size: {len(r.content)} bytes")
        parsed = feedparser.parse(r.content)
        print(f"Articles inside: {len(parsed.entries)}")
        if parsed.entries:
            print(f"First article: {parsed.entries[0].get('title', '')[:70]}")
    except Exception as e:
        print(f"CONNECTION PROBLEM: {type(e).__name__}: {str(e)[:150]}")

print("\nDone. Send this full output back for diagnosis.")
