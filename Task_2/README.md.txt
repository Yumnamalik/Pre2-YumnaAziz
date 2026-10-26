Task 2 — 100,000-Article Scraping Project (Progress Report)
Status: WORK IN PROGRESS — 50,710 / 100,000 real articles saved (50.7%), as of 26 October 2026.
The task
Scrape 100,000 news articles with no limit on the number of sources.
Every article has the same five fields: url, title, content,
published_time, author. Storage is in BOTH split CSV files and a
PostgreSQL database. Discovery is by scraping only: each source's own
RSS feeds and sitemaps. No Google News RSS and no news APIs are used.
Current totals (verified)
Stage
Result
Discovery
138,786 links collected (58 original sources: 120,000 links, plus batch 1: 18,786 links from 10 new sources)
Phase 1, original pool
36,698 saved out of 95,970 tried (58,023 failed, 1,279 duplicates skipped)
Browser chunks
Total reached 37,575 (Pass A: 300/300 saved in each of the last two chunks; NYT/WSJ pass skipped while the site guard is hot; Bloomberg skipped, see below)
Phase 1, new sources batch 1
13,135 saved out of 18,786 tried (2,802 failed, 2,849 duplicates skipped)
Total now
50,710 real articles. CSV parts = PostgreSQL = 50,710. Remaining: 49,290.
How it works
Discovery: RSS feeds first, then sitemap top-up per source, with a
  checkpoint saved after every source so an interrupted run resumes
  instead of restarting. New sources are added append-only: old links
  are never rewritten.
Phase 1 (async): 100 downloads at once, at most 2 per website
  (politeness limit), 20-second timeout with retries, non-article URLs
  (audio/series/brand pages) skipped before downloading, per-source
  tried/saved/failed counts, and a failure-reason file for the browser
  phase. Rows are saved in batches of 200, and saving stops at exactly
  100,000 articles with real content.
Browser phase: real visible Chrome, one page at a time, with
  human-like waits, a fresh page per link, and a browser restart every
  100 links. Links that fail twice in the browser are left for the
  final fallback instead of being retried forever.
CAPTCHA: only classic puzzle CAPTCHAs are handled, fully in code:
  the page's public sitekey is read, sent to a solving service, and
  the returned token is submitted. Nothing is ever filled in by hand.
  Behaviour guards (DataDome "press and hold", PerimeterX) cannot be
  solved: Bloomberg is blocked by DataDome in every attempt, so its
  links go to the fallback at the end and are never counted toward
  the 100,000.
Honesty rule: fallback metadata rows (title/time/author only, no
  content) are NEVER counted toward the 100,000. No row is ever
  duplicated or invented. Shortfalls are reported, not hidden.
New sources, batch 1 (saved / tried)
Source
Saved
Tried
Buenos Aires Times
2,057
2,100
The Korea Times
1,885
2,100
Mother Jones
1,829
2,092
Fortune
1,607
2,090
The Intercept
1,518
2,100
CalMatters
1,460
2,094
Hindustan Times
1,426
2,000
Texas Tribune
1,266
2,100
Voice of America
87
2,100
MercoPress
0
10
Voice of America saved only 87 because 1,811 of its links matched
titles already saved from other sources (duplicate stories are
skipped, not written twice). MercoPress produced only 10 links and
all 10 failed, so it is dropped. Four probed candidates were dead and
were never added: PBS NewsHour, Times of Israel, Gulf News,
The Atlantic.
Main failure reasons
Batch 1: TimeoutError 2,607 (slow sites); HTTP 503: 70; empty
  content: 51; HTTP 429 (rate limited): 41; the rest are tiny.
Original pool: TimeoutError 35,164; HTTP 403 (blocked): 9,381;
  empty content: 6,525; HTTP 429: 1,898; the rest are tiny.
Failed links are not lost: they go to the browser queue and are
  retried there with real Chrome.
What remains
49,290 more real articles, to be closed by (1) more new-source
batches using the same probe-then-discover-then-phase-1 method, and
(2) browser chunks for the failed links (ordinary failures first;
the NYT/WSJ pass only after the site guard has cooled down;
Bloomberg stays skipped). The fallback script runs only at the very
end, and its rows are reported separately, never counted toward
100,000.
Files in this folder
Code: config100.py, discover_100k.py, phase1_async.py,
  phase2_browser_100k.py, captcha_solver.py,
  finish_fallback100.py, storage100.py, check_sources.py,
  check_100k.py, main_100k.py, utils100.py,
  sitemap_topup100.py, new_sources100.py, probe_new100.py,
  discover_new100.py, requirements.txt
Guides: README_100K_GUIDE.md, README_V6_GUIDE.md
Data: output/articles_part1.csv, output/articles_part2.csv,
  output/articles_part3.csv (50,710 rows in total, split because
  GitHub rejects any single file over 100 MB)
Discovery inputs (optional): output/discovered_100k.csv,
  output/discovered_new.csv
Note: the PostgreSQL database itself cannot be uploaded to GitHub.
The CSV part files above are the portable copy of the same data and
hold exactly the same 50,710 rows as the database.
How to run
pip install -r requirements.txt
playwright install chromium
# Set the database password in the SAME terminal window (PowerShell):
#   $env:PGPASSWORD = "your-password"
python discover_100k.py          # discovery (already done)
python phase1_async.py           # phase 1, original pool (already done)
python phase1_async.py output/discovered_new.csv   # phase 1, new sources
python phase2_browser_100k.py    # browser chunks (Pass B skippable via SKIP_PASS_B)
python check_100k.py             # progress check (quote the "Real articles" line)