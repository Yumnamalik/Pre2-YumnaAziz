"""
check_replacements.py - Test candidate replacement sources on YOUR machine.

5 sources always fail from this network (connection reset / 403 / 419):
Hacker News, The Hindu, Times of India, Arab News, Straits Times -
the same class of problem as Al Jazeera in the first project.
The rule we learned there: do not fight it forever - REPLACE them,
and keep this output as the proof of why.

Every candidate below was already verified alive from the other side.
Now they must pass on YOUR machine: HTTP 200 + articles inside > 0.
We need at least 5 winners (6 if ABC News US keeps resetting too).

Run:  python check_replacements.py
"""
import feedparser
import requests

from config30 import HEADERS

CANDIDATES = [
    ("Express Tribune", "https://tribune.com.pk/feed/home"),
    ("The News Intl", "https://www.thenews.com.pk/rss/1/1"),
    ("The Conversation", "https://theconversation.com/global/articles.atom"),
    ("Business Recorder", "https://www.brecorder.com/feeds/latest-news"),
    ("Time", "https://time.com/feed/"),
    ("CNA Singapore", "https://www.channelnewsasia.com/rssfeeds/8395986"),
    ("Newsweek", "https://www.newsweek.com/rss"),
    ("Sky News", "https://feeds.skynews.com/feeds/rss/home.xml"),
    ("The Verge", "https://www.theverge.com/rss/index.xml"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
]

winners = []
for name, url in CANDIDATES:
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        n = len(feedparser.parse(r.content).entries)
        ok = r.status_code == 200 and n > 0
        print(f"{name}: HTTP {r.status_code}, articles {n}  {'<<< WINNER' if ok else ''}")
        if ok:
            winners.append(name)
    except Exception as e:
        print(f"{name}: CONNECTION PROBLEM: {type(e).__name__}: {str(e)[:120]}")

print(f"\nWinners on this machine: {len(winners)} -> {', '.join(winners)}")
print("Send this full output back - the config will be updated with the winners.")
