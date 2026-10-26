"""
new_sources100.py - UNPROBED candidate sources for topping up to 100,000.

These 14 sources are NOT in config100.py's 58. Their feed addresses
are the sites' public RSS feeds as known in October 2026 - they have
NOT been tested on the user's machine yet. That is exactly what
probe_new100.py is for: it tests every feed there and writes only
the alive sources to output/new_sources_alive.json. A wrong or moved
feed is dropped by the probe, harmlessly, before discovery spends
any real time on it.

Deliberately NOT in this list: Al Jazeera and ABC News US (both
connection-reset from the user's network, proven in Projects 1-2),
AP News and Forbes (already rejected as dead/bad feeds), and
heavily paywalled sites (Financial Times, Haaretz) whose articles
would fail anyway.

To add more candidates later, append one dict per source in the
same shape (name, domain, phase 1, feeds) and re-run probe_new100.py.
"""

NEW_SOURCES = [
    {"name": "PBS NewsHour", "domain": "pbs.org", "phase": 1,
     "feeds": ["https://www.pbs.org/newshour/feed"]},
    {"name": "Fortune", "domain": "fortune.com", "phase": 1,
     "feeds": ["https://fortune.com/feed/"]},
    {"name": "Mother Jones", "domain": "motherjones.com", "phase": 1,
     "feeds": ["https://www.motherjones.com/feed/"]},
    {"name": "The Intercept", "domain": "theintercept.com", "phase": 1,
     "feeds": ["https://theintercept.com/feed/"]},
    {"name": "Texas Tribune", "domain": "texastribune.org", "phase": 1,
     "feeds": ["https://www.texastribune.org/feed/"]},
    {"name": "CalMatters", "domain": "calmatters.org", "phase": 1,
     "feeds": ["https://calmatters.org/feed/"]},
    {"name": "Times of Israel", "domain": "timesofisrael.com", "phase": 1,
     "feeds": ["https://www.timesofisrael.com/feed/"]},
    {"name": "Gulf News", "domain": "gulfnews.com", "phase": 1,
     "feeds": ["https://gulfnews.com/rss"]},
    {"name": "Hindustan Times", "domain": "hindustantimes.com", "phase": 1,
     "feeds": ["https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml"]},
    {"name": "The Atlantic", "domain": "theatlantic.com", "phase": 1,
     "feeds": ["https://www.theatlantic.com/feed/"]},
    {"name": "Voice of America", "domain": "voanews.com", "phase": 1,
     "feeds": ["https://www.voanews.com/rss"]},
    {"name": "Buenos Aires Times", "domain": "batimes.com.ar", "phase": 1,
     "feeds": ["https://www.batimes.com.ar/rss"]},
    {"name": "MercoPress", "domain": "en.mercopress.com", "phase": 1,
     "feeds": ["https://en.mercopress.com/rss"]},
    {"name": "The Korea Times", "domain": "koreatimes.co.kr", "phase": 1,
     "feeds": ["https://www.koreatimes.co.kr/www/rss/rss.xml"]},
]
