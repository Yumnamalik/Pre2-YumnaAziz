"""
config100.py - Sources and settings for the 100,000-article ASYNC project.

SOURCES 1-30: copied unchanged from the 10,000-article project -
they were verified on the user's own machine (Oct 2026).
The other sources were probed with check_sources.py on the user's
own machine (Oct 2026): 12 dead ones were REMOVED from this list
(Indian Express, Metro UK, AP News, Chicago Tribune, Jakarta Post,
NHK World, The Star Malaysia, Manila Bulletin, Korea Herald,
Samaa TV, Taipei Times, The Japan News). 58 alive sources remain.

EXACT-100,000 RULE (the user's explicit requirement, Oct 2026):
this project does NOT stop at "whatever we got". Discovery collects
a BUFFER (DISCOVERY_TARGET = 120,000 links) because some links always
fail, and scraping stops at EXACTLY TARGET_ROWS = 100,000 saved
articles with real content. Fallback metadata rows are NEVER counted
toward the 100,000. If real links run out before 100,000, the answer
is more sources - never duplicated or invented rows.
"""

import os

SOURCES = [{'name': 'BBC News', 'domain': 'bbc.com', 'phase': 1, 'feeds': ['https://feeds.bbci.co.uk/news/rss.xml', 'https://feeds.bbci.co.uk/news/world/rss.xml', 'https://feeds.bbci.co.uk/news/uk/rss.xml', 'https://feeds.bbci.co.uk/news/business/rss.xml', 'https://feeds.bbci.co.uk/news/politics/rss.xml', 'https://feeds.bbci.co.uk/news/health/rss.xml', 'https://feeds.bbci.co.uk/news/technology/rss.xml', 'https://feeds.bbci.co.uk/news/science_and_environment/rss.xml', 'https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml', 'https://feeds.bbci.co.uk/news/education/rss.xml']}, {'name': 'The Guardian', 'domain': 'theguardian.com', 'phase': 1, 'feeds': ['https://www.theguardian.com/world/rss', 'https://www.theguardian.com/uk-news/rss', 'https://www.theguardian.com/us-news/rss', 'https://www.theguardian.com/politics/rss', 'https://www.theguardian.com/business/rss', 'https://www.theguardian.com/technology/rss', 'https://www.theguardian.com/science/rss', 'https://www.theguardian.com/environment/rss', 'https://www.theguardian.com/sport/rss', 'https://www.theguardian.com/culture/rss']}, {'name': 'NPR', 'domain': 'npr.org', 'phase': 1, 'feeds': ['https://feeds.npr.org/1001/rss.xml', 'https://feeds.npr.org/1002/rss.xml', 'https://feeds.npr.org/1003/rss.xml', 'https://feeds.npr.org/1004/rss.xml', 'https://feeds.npr.org/1006/rss.xml', 'https://feeds.npr.org/1007/rss.xml', 'https://feeds.npr.org/1009/rss.xml', 'https://feeds.npr.org/1019/rss.xml', 'https://feeds.npr.org/1025/rss.xml', 'https://feeds.npr.org/1048/rss.xml']}, {'name': 'DW News', 'domain': 'dw.com', 'phase': 1, 'feeds': ['https://rss.dw.com/rdf/rss-en-all', 'https://rss.dw.com/rdf/rss-en-world', 'https://rss.dw.com/rdf/rss-en-eu', 'https://rss.dw.com/rdf/rss-en-bus', 'https://rss.dw.com/rdf/rss-en-sci', 'https://rss.dw.com/rdf/rss-en-cul', 'https://rss.dw.com/rdf/rss-en-sports', 'https://rss.dw.com/rdf/rss-en-asia']}, {'name': 'CNN', 'domain': 'cnn.com', 'phase': 1, 'feeds': ['http://rss.cnn.com/rss/edition.rss', 'http://rss.cnn.com/rss/edition_world.rss', 'http://rss.cnn.com/rss/edition_us.rss', 'http://rss.cnn.com/rss/edition_europe.rss', 'http://rss.cnn.com/rss/cnn_tech.rss', 'http://rss.cnn.com/rss/edition_entertainment.rss', 'http://rss.cnn.com/rss/edition_sport.rss', 'http://rss.cnn.com/rss/edition_travel.rss']}, {'name': 'TechCrunch', 'domain': 'techcrunch.com', 'phase': 1, 'feeds': ['https://techcrunch.com/feed/', 'https://techcrunch.com/category/startups/feed/', 'https://techcrunch.com/category/artificial-intelligence/feed/', 'https://techcrunch.com/category/apps/feed/', 'https://techcrunch.com/category/venture/feed/', 'https://techcrunch.com/category/security/feed/', 'https://techcrunch.com/category/transportation/feed/', 'https://techcrunch.com/category/gadgets/feed/']}, {'name': 'Ars Technica', 'domain': 'arstechnica.com', 'phase': 1, 'feeds': ['https://feeds.arstechnica.com/arstechnica/index', 'https://feeds.arstechnica.com/arstechnica/technology-lab', 'https://feeds.arstechnica.com/arstechnica/science', 'https://feeds.arstechnica.com/arstechnica/gaming', 'https://feeds.arstechnica.com/arstechnica/cars', 'https://feeds.arstechnica.com/arstechnica/business', 'https://feeds.arstechnica.com/arstechnica/tech-policy']}, {'name': 'New York Times', 'domain': 'nytimes.com', 'phase': 2, 'feeds': ['https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/World.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/US.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/Business.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/Science.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/Health.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/Politics.xml', 'https://rss.nytimes.com/services/xml/rss/nyt/Arts.xml']}, {'name': 'WSJ', 'domain': 'wsj.com', 'phase': 2, 'feeds': ['https://feeds.content.dowjones.io/public/rss/RSSOpinion', 'https://feeds.content.dowjones.io/public/rss/RSSWorldNews', 'https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness', 'https://feeds.content.dowjones.io/public/rss/RSSMarketsMain', 'https://feeds.content.dowjones.io/public/rss/RSSWSJD', 'https://feeds.content.dowjones.io/public/rss/RSSLifestyle', 'https://feeds.a.dj.com/rss/RSSWorldNews.xml']}, {'name': 'Bloomberg', 'domain': 'bloomberg.com', 'phase': 3, 'feeds': ['https://feeds.bloomberg.com/markets/news.rss', 'https://feeds.bloomberg.com/politics/news.rss', 'https://feeds.bloomberg.com/technology/news.rss', 'https://feeds.bloomberg.com/economics/news.rss', 'https://feeds.bloomberg.com/industries/news.rss']}, {'name': 'France 24', 'domain': 'france24.com', 'phase': 1, 'feeds': ['https://www.france24.com/en/rss', 'https://www.france24.com/en/europe/rss', 'https://www.france24.com/en/americas/rss', 'https://www.france24.com/en/asia-pacific/rss', 'https://www.france24.com/en/middle-east/rss', 'https://www.france24.com/en/africa/rss', 'https://www.france24.com/en/sport/rss', 'https://www.france24.com/en/culture/rss']}, {'name': 'Euronews', 'domain': 'euronews.com', 'phase': 1, 'feeds': ['https://www.euronews.com/rss?level=theme&name=news', 'https://www.euronews.com/rss?level=theme&name=business', 'https://www.euronews.com/rss?level=theme&name=sport', 'https://www.euronews.com/rss?level=theme&name=culture', 'https://www.euronews.com/rss?level=section&name=travel']}, {'name': 'Independent', 'domain': 'independent.co.uk', 'phase': 1, 'feeds': ['https://www.independent.co.uk/news/world/rss', 'https://www.independent.co.uk/news/uk/rss', 'https://www.independent.co.uk/news/business/rss', 'https://www.independent.co.uk/sport/rss', 'https://www.independent.co.uk/life-style/rss', 'https://www.independent.co.uk/news/science/rss']}, {'name': 'Wired', 'domain': 'wired.com', 'phase': 1, 'feeds': ['https://www.wired.com/feed/rss']}, {'name': 'Engadget', 'domain': 'engadget.com', 'phase': 1, 'feeds': ['https://www.engadget.com/rss.xml']}, {'name': 'NBC News', 'domain': 'nbcnews.com', 'phase': 1, 'feeds': ['https://feeds.nbcnews.com/nbcnews/public/news']}, {'name': 'CBC Canada', 'domain': 'cbc.ca', 'phase': 1, 'feeds': ['https://rss.cbc.ca/lineup/topstories.xml']}, {'name': 'ABC Australia', 'domain': 'abc.net.au', 'phase': 1, 'feeds': ['https://www.abc.net.au/news/feed/2942460/rss.xml']}, {'name': 'Dawn', 'domain': 'dawn.com', 'phase': 1, 'feeds': ['https://www.dawn.com/feeds/home']}, {'name': 'Japan Times', 'domain': 'japantimes.co.jp', 'phase': 1, 'feeds': ['https://www.japantimes.co.jp/feed/']}, {'name': 'Axios', 'domain': 'axios.com', 'phase': 1, 'feeds': ['https://api.axios.com/feed/']}, {'name': 'Business Insider', 'domain': 'businessinsider.com', 'phase': 1, 'feeds': ['https://www.businessinsider.com/rss']}, {'name': 'Politico', 'domain': 'politico.com', 'phase': 1, 'feeds': ['https://rss.politico.com/politics-news.xml']}, {'name': 'MIT News', 'domain': 'news.mit.edu', 'phase': 1, 'feeds': ['https://news.mit.edu/rss/feed']}, {'name': 'Express Tribune', 'domain': 'tribune.com.pk', 'phase': 1, 'feeds': ['https://tribune.com.pk/feed/home', 'https://tribune.com.pk/pakistan/feed/', 'https://tribune.com.pk/business/feed/', 'https://tribune.com.pk/world/feed/', 'https://tribune.com.pk/sports/feed/']}, {'name': 'The News Intl', 'domain': 'thenews.com.pk', 'phase': 1, 'feeds': ['https://www.thenews.com.pk/rss/1/1', 'https://www.thenews.com.pk/rss/1/2', 'https://www.thenews.com.pk/rss/1/3']}, {'name': 'The Conversation', 'domain': 'theconversation.com', 'phase': 1, 'feeds': ['https://theconversation.com/global/articles.atom', 'https://theconversation.com/us/articles.atom', 'https://theconversation.com/uk/articles.atom', 'https://theconversation.com/au/articles.atom']}, {'name': 'Business Recorder', 'domain': 'brecorder.com', 'phase': 1, 'feeds': ['https://www.brecorder.com/feeds/latest-news']}, {'name': 'Time', 'domain': 'time.com', 'phase': 1, 'feeds': ['https://time.com/feed/']}, {'name': 'CNA Singapore', 'domain': 'channelnewsasia.com', 'phase': 1, 'feeds': ['https://www.channelnewsasia.com/rssfeeds/8395986']}, {'name': 'Sky News', 'domain': 'skynews.com', 'phase': 1, 'feeds': ['https://feeds.skynews.com/feeds/rss/home.xml', 'https://feeds.skynews.com/feeds/rss/world.xml', 'https://feeds.skynews.com/feeds/rss/business.xml']}, {'name': 'The Verge', 'domain': 'theverge.com', 'phase': 1, 'feeds': ['https://www.theverge.com/rss/index.xml']}, {'name': 'MarketWatch', 'domain': 'marketwatch.com', 'phase': 1, 'feeds': ['https://www.marketwatch.com/rss']}, {'name': 'Vox', 'domain': 'vox.com', 'phase': 1, 'feeds': ['https://www.vox.com/rss/index.xml']}, {'name': 'HuffPost', 'domain': 'huffpost.com', 'phase': 1, 'feeds': ['https://www.huffpost.com/section/front-page/feed']}, {'name': 'Yahoo News', 'domain': 'news.yahoo.com', 'phase': 1, 'feeds': ['https://news.yahoo.com/rss/']}, {'name': 'CBS News', 'domain': 'cbsnews.com', 'phase': 1, 'feeds': ['https://www.cbsnews.com/latest/rss/main']}, {'name': 'NY Post', 'domain': 'nypost.com', 'phase': 1, 'feeds': ['https://nypost.com/feed/']}, {'name': 'CNBC', 'domain': 'cnbc.com', 'phase': 1, 'feeds': ['https://www.cnbc.com/id/100003114/device/rss/rss.html']}, {'name': 'The Hill', 'domain': 'thehill.com', 'phase': 1, 'feeds': ['https://thehill.com/rss/']}, {'name': 'ProPublica', 'domain': 'propublica.org', 'phase': 1, 'feeds': ['https://www.propublica.org/feeds/propublica/main']}, {'name': 'Rolling Stone', 'domain': 'rollingstone.com', 'phase': 1, 'feeds': ['https://www.rollingstone.com/feed/']}, {'name': 'NDTV', 'domain': 'ndtv.com', 'phase': 1, 'feeds': ['https://feeds.feedburner.com/ndtvnews-top-stories']}, {'name': 'ARY News', 'domain': 'arynews.tv', 'phase': 1, 'feeds': ['https://arynews.tv/feed/']}, {'name': 'Daily Sabah', 'domain': 'dailysabah.com', 'phase': 1, 'feeds': ['https://www.dailysabah.com/rss']}, {'name': 'The Diplomat', 'domain': 'thediplomat.com', 'phase': 1, 'feeds': ['https://thediplomat.com/feed/']}, {'name': 'LA Times', 'domain': 'latimes.com', 'phase': 1, 'feeds': ['https://www.latimes.com/rss2.0.xml']}, {'name': 'Daily Mail', 'domain': 'dailymail.co.uk', 'phase': 1, 'feeds': ['https://www.dailymail.co.uk/articles.rss']}, {'name': 'Fox News', 'domain': 'foxnews.com', 'phase': 1, 'feeds': ['https://moxie.foxnews.com/google-publisher/latest.xml']}, {'name': 'Bangkok Post', 'domain': 'bangkokpost.com', 'phase': 1, 'feeds': ['https://www.bangkokpost.com/rss/data/topstories.xml']}, {'name': 'FiveThirtyEight', 'domain': 'fivethirtyeight.com', 'phase': 1, 'feeds': ['https://fivethirtyeight.com/feed/']}, {'name': 'Vietnam News', 'domain': 'vietnamnews.vn', 'phase': 1, 'feeds': ['https://vietnamnews.vn/rss']}, {'name': 'Middle East Eye', 'domain': 'middleeasteye.net', 'phase': 1, 'feeds': ['https://www.middleeasteye.net/rss']}, {'name': 'Jerusalem Post', 'domain': 'jpost.com', 'phase': 1, 'feeds': ['https://www.jpost.com/rss/rssfeedsfrontpage.aspx']}, {'name': 'Dunya News', 'domain': 'dunyanews.tv', 'phase': 1, 'feeds': ['https://dunyanews.tv/feed/']}, {'name': 'Geo News', 'domain': 'geo.tv', 'phase': 1, 'feeds': ['https://www.geo.tv/rss/1/0']}, {'name': 'Euractiv', 'domain': 'euractiv.com', 'phase': 1, 'feeds': ['https://www.euractiv.com/feed/']}, {'name': 'EUobserver', 'domain': 'euobserver.com', 'phase': 1, 'feeds': ['https://euobserver.com/rss']}]

TOTAL_TARGET = 100000
# Articles that must be saved with real content - the hard stop.
TARGET_ROWS = 100000
# Discovery collects MORE links than needed, because some always fail
# (blocked pages, dead links, duplicates). The buffer is what makes
# exactly 100,000 honestly reachable.
DISCOVERY_TARGET = 120000
# Average needed per source: 120000 / 58 = about 2068. Every source's
# real ceiling is different, so this is a quota, not a promise.
TARGET_PER_SOURCE = 2100
BONUS_CAP = 8000  # one big sitemap pool may give at most this many

# Output is always created inside this project folder, no matter
# from where the program is started.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
DISCOVERED_CSV = os.path.join(OUTPUT_DIR, "discovered_100k.csv")
BROWSER_LINKS_CSV = os.path.join(OUTPUT_DIR, "browser_links.csv")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/126.0.0.0 Safari/537.36",
    # v6: an Accept header. Some servers answer 406 (Not Acceptable)
    # when it is missing, even though the page itself is public.
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# ---- Async settings ----
MAX_CONCURRENT = 100      # how many downloads run at the same time
PER_DOMAIN_LIMIT = 2      # max 2 at the same time on ONE website - politeness, do not raise
REQUEST_TIMEOUT = 20      # seconds per request (v6: 15 -> 20, slow sites get a little more time)
MAX_RETRIES = 3           # retries for a failed article (with waiting time between tries)

# ---- Storage settings ----
CSV_PART_SIZE = 25000     # rows per CSV part -> 100,000 rows = 4 files
CSV_FIELDS = ["source", "url", "title", "content", "published_time", "author"]

# ---- Postgres settings (from environment variables, never typed here) ----
# Windows (PowerShell):  $env:PGPASSWORD = "your-password"
# Then run the scripts from the SAME terminal window.
DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "newsdb"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", ""),
}

# ---- CAPTCHA solver settings (classic challenges only, see captcha_solver.py) ----
# The API key of the solving service, from an environment variable only.
# Never write it in this file and never commit it to GitHub.
CAPTCHA_API_KEY = os.environ.get("CAPTCHA_API_KEY", "")
