"""
config30.py - 30 sources for the 10,000-article threaded project.

The original 10 sources (BBC...Bloomberg) are unchanged.
The 20 new sources were chosen by a LIVE TEST (Oct 2026):
at least one RSS feed of every new source responded successfully.
The ones that failed (Washington Post 502, USA Today 402,
Telegraph 402, SCMP 403, Forbes/Al Arabiya wrong address)
are NOT in this list.

REPLACEMENTS (Oct 2026, same rule as Al Jazeera -> DW in project 1):
6 sources could not be reached from the user's own network at all
(Hacker News 419, Arab News 403, and connection-reset 10054 for
The Hindu, Times of India, Straits Times and the unreliable
ABC News US) - even though their feeds work from elsewhere.
They were replaced by sources TESTED ON THE USER'S OWN MACHINE:
Express Tribune, The News Intl, The Conversation,
Business Recorder, Time, CNA Singapore - all HTTP 200 with
articles (Express Tribune's main feed alone gave 73).
Reserve winners, also tested OK on her machine: Sky News,
The Verge, MarketWatch.

IMPORTANT: 10000 / 30 = about 333 articles per source.
But every source's RSS pool is different - one gives 350,
another only 100. So this project does NOT force equal counts:
TARGET_PER_SOURCE is a quota, and the discovery report will
show each source's real ceiling, exactly like the first project.
"""

# Phase 1 sources from the first project = threaded scraping runs on these
# Phase 2/3 sources (NYT, WSJ, Bloomberg) stay with the browser -
# threading browsers eats too much RAM, so they remain sequential.

SOURCES = [
    # ---------- The original 10 ----------
    {"name": "BBC News", "phase": 1, "feeds": [
        "https://feeds.bbci.co.uk/news/rss.xml", "https://feeds.bbci.co.uk/news/world/rss.xml",
        "https://feeds.bbci.co.uk/news/uk/rss.xml", "https://feeds.bbci.co.uk/news/business/rss.xml",
        "https://feeds.bbci.co.uk/news/politics/rss.xml", "https://feeds.bbci.co.uk/news/health/rss.xml",
        "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
        "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
        "https://feeds.bbci.co.uk/news/education/rss.xml"]},
    {"name": "The Guardian", "phase": 1, "feeds": [
        f"https://www.theguardian.com/{s}/rss" for s in
        ["world", "uk-news", "us-news", "politics", "business",
         "technology", "science", "environment", "sport", "culture"]]},
    {"name": "NPR", "phase": 1, "feeds": [
        f"https://feeds.npr.org/{i}/rss.xml" for i in
        [1001, 1002, 1003, 1004, 1006, 1007, 1009, 1019, 1025, 1048]]},
    {"name": "DW News", "phase": 1, "feeds": [
        "https://rss.dw.com/rdf/rss-en-all", "https://rss.dw.com/rdf/rss-en-world",
        "https://rss.dw.com/rdf/rss-en-eu", "https://rss.dw.com/rdf/rss-en-bus",
        "https://rss.dw.com/rdf/rss-en-sci", "https://rss.dw.com/rdf/rss-en-cul",
        "https://rss.dw.com/rdf/rss-en-sports", "https://rss.dw.com/rdf/rss-en-asia"]},
    {"name": "CNN", "phase": 1, "feeds": [
        "http://rss.cnn.com/rss/edition.rss", "http://rss.cnn.com/rss/edition_world.rss",
        "http://rss.cnn.com/rss/edition_us.rss", "http://rss.cnn.com/rss/edition_europe.rss",
        "http://rss.cnn.com/rss/cnn_tech.rss", "http://rss.cnn.com/rss/edition_entertainment.rss",
        "http://rss.cnn.com/rss/edition_sport.rss", "http://rss.cnn.com/rss/edition_travel.rss"]},
    {"name": "TechCrunch", "phase": 1, "feeds": [
        "https://techcrunch.com/feed/", "https://techcrunch.com/category/startups/feed/",
        "https://techcrunch.com/category/artificial-intelligence/feed/",
        "https://techcrunch.com/category/apps/feed/", "https://techcrunch.com/category/venture/feed/",
        "https://techcrunch.com/category/security/feed/",
        "https://techcrunch.com/category/transportation/feed/",
        "https://techcrunch.com/category/gadgets/feed/"]},
    {"name": "Ars Technica", "phase": 1, "feeds": [
        f"https://feeds.arstechnica.com/arstechnica/{s}" for s in
        ["index", "technology-lab", "science", "gaming", "cars", "business", "tech-policy"]]},
    {"name": "New York Times", "phase": 2, "feeds": [
        f"https://rss.nytimes.com/services/xml/rss/nyt/{s}.xml" for s in
        ["HomePage", "World", "US", "Business", "Technology", "Science", "Health", "Politics", "Arts"]]},
    {"name": "WSJ", "phase": 2, "feeds": [
        "https://feeds.content.dowjones.io/public/rss/RSSOpinion",
        "https://feeds.content.dowjones.io/public/rss/RSSWorldNews",
        "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness",
        "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain",
        "https://feeds.content.dowjones.io/public/rss/RSSWSJD",
        "https://feeds.content.dowjones.io/public/rss/RSSLifestyle",
        "https://feeds.a.dj.com/rss/RSSWorldNews.xml"]},
    {"name": "Bloomberg", "phase": 3, "feeds": [
        f"https://feeds.bloomberg.com/{s}/news.rss" for s in
        ["markets", "politics", "technology", "economics", "industries"]]},

    # ---------- The new 20 (all LIVE TESTED, Oct 2026) ----------
    {"name": "France 24", "phase": 1, "feeds": [
        "https://www.france24.com/en/rss", "https://www.france24.com/en/europe/rss",
        "https://www.france24.com/en/americas/rss", "https://www.france24.com/en/asia-pacific/rss",
        "https://www.france24.com/en/middle-east/rss", "https://www.france24.com/en/africa/rss",
        "https://www.france24.com/en/sport/rss", "https://www.france24.com/en/culture/rss"]},
    {"name": "Euronews", "phase": 1, "feeds": [
        "https://www.euronews.com/rss?level=theme&name=news",
        "https://www.euronews.com/rss?level=theme&name=business",
        "https://www.euronews.com/rss?level=theme&name=sport",
        "https://www.euronews.com/rss?level=theme&name=culture",
        "https://www.euronews.com/rss?level=section&name=travel"]},
    {"name": "Independent", "phase": 1, "feeds": [
        "https://www.independent.co.uk/news/world/rss", "https://www.independent.co.uk/news/uk/rss",
        "https://www.independent.co.uk/news/business/rss", "https://www.independent.co.uk/sport/rss",
        "https://www.independent.co.uk/life-style/rss", "https://www.independent.co.uk/news/science/rss"]},
    {"name": "Wired", "phase": 1, "feeds": ["https://www.wired.com/feed/rss"]},
    {"name": "Engadget", "phase": 1, "feeds": ["https://www.engadget.com/rss.xml"]},
    {"name": "NBC News", "phase": 1, "feeds": ["https://feeds.nbcnews.com/nbcnews/public/news"]},
    {"name": "CBC Canada", "phase": 1, "feeds": ["https://rss.cbc.ca/lineup/topstories.xml"]},
    {"name": "ABC Australia", "phase": 1, "feeds": ["https://www.abc.net.au/news/feed/2942460/rss.xml"]},
    {"name": "Dawn", "phase": 1, "feeds": ["https://www.dawn.com/feeds/home"]},
    {"name": "Japan Times", "phase": 1, "feeds": ["https://www.japantimes.co.jp/feed/"]},
    {"name": "Axios", "phase": 1, "feeds": ["https://api.axios.com/feed/"]},
    {"name": "Business Insider", "phase": 1, "feeds": ["https://www.businessinsider.com/rss"]},
    {"name": "Politico", "phase": 1, "feeds": ["https://rss.politico.com/politics-news.xml"]},
    {"name": "MIT News", "phase": 1, "feeds": ["https://news.mit.edu/rss/feed"]},
    # ---------- The 6 replacements (tested on the user's own machine) ----------
    {"name": "Express Tribune", "phase": 1, "feeds": [
        "https://tribune.com.pk/feed/home", "https://tribune.com.pk/pakistan/feed/",
        "https://tribune.com.pk/business/feed/", "https://tribune.com.pk/world/feed/",
        "https://tribune.com.pk/sports/feed/"]},
    {"name": "The News Intl", "phase": 1, "feeds": [
        "https://www.thenews.com.pk/rss/1/1", "https://www.thenews.com.pk/rss/1/2",
        "https://www.thenews.com.pk/rss/1/3"]},
    {"name": "The Conversation", "phase": 1, "feeds": [
        "https://theconversation.com/global/articles.atom",
        "https://theconversation.com/us/articles.atom",
        "https://theconversation.com/uk/articles.atom",
        "https://theconversation.com/au/articles.atom"]},
    {"name": "Business Recorder", "phase": 1, "feeds": ["https://www.brecorder.com/feeds/latest-news"]},
    {"name": "Time", "phase": 1, "feeds": ["https://time.com/feed/"]},
    {"name": "CNA Singapore", "phase": 1, "feeds": ["https://www.channelnewsasia.com/rssfeeds/8395986"]},
]

TOTAL_TARGET = 10000
TARGET_PER_SOURCE = 334   # 10000 / 30 - a quota; every source's real ceiling is different

# Output is always created inside this project folder, no matter
# from where the program is started (Run button or terminal).
# (The first version depended on the current folder, which caused
# the 'output/articles_10000.csv' FileNotFoundError.)
import os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_CSV = os.path.join(BASE_DIR, "output", "articles_10000.csv")
BROWSER_LINKS_CSV = os.path.join(BASE_DIR, "output", "browser_links.csv")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

# ---- Threading settings (change only if you understand them) ----
MAX_WORKERS = 12          # how many articles download at the same time - more = faster, but more = higher block risk
PER_DOMAIN_LIMIT = 2      # max 2 at the same time on ONE website - this is the real politeness protection
REQUEST_TIMEOUT = 15
