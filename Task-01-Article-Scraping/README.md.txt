Final Report — 10,000-Article Threaded News Scraping Project
Student: Yumna (AI/ML Intern)
Date completed: 24 October 2026
Final result: 9,841 rows in output/articles_10000.csv
(9,500 fully scraped articles + 340 metadata rows from the safety net;
159 discovered links excluded honestly — see "The 159 gap" below.)

1. Task
Collect 10,000 news articles from 30 sources into one CSV with the fields:
source, url, title, content, published_time, author.
This was a follow-up to the earlier 1,000-article project. The new requirement
was threading — many articles fetched in parallel to cut the running time —
while keeping the same three-phase structure (direct scraping, browser
automation, CAPTCHA-protected sites) and the same honesty rule:
report the real numbers, never duplicate or fabricate rows to reach a target.
2. Discovery — how 10,000 URLs were found (3 stages)
Stage
What it does
Running total (on my machine)
RSS feeds (feedparser)
Read every source's RSS feeds in parallel and collect article links
3,578
Sitemap top-up
Read each site's robots.txt, follow its sitemap index, and collect article URLs until each source reaches its quota of 334
6,361
Bonus redistribution
Sources with very large sitemaps (cap 1,500 per source) fill the remaining gap
10,000 URLs
Source replacement (evidence-based): 6 of the original sources were
unreachable from my network on every method — Hacker News (HTTP 419),
Arab News (HTTP 403), and The Hindu, Times of India, Straits Times and
ABC News US (connection reset, the same failure class as Al Jazeera in
project 1). They were replaced by sources verified alive from my machine:
Express Tribune, The News International, The Conversation, Business Recorder,
Time, and CNA (Singapore). Final list: exactly 30 working sources.
3. Phase 1 — Threaded scraping (requests + BeautifulSoup)
Design (phase1_threaded.py):
ThreadPoolExecutor with 12 worker threads
A per-domain limit of 2 (semaphore per site) so no single website is hit
  hard — this is deliberate politeness, and it prevents IP bans
One requests.Session per thread (thread-local), 15-second timeout
Only the main thread writes the CSV (no file corruption from parallel writes)
Resume: URLs already in the CSV are skipped, so a run can be stopped and
  continued safely
Benchmark on the same 20 articles: ~10–11.5 s sequential vs 1.9 s threaded (≈5–6× faster).
Result: 7,155 rows in 81.1 minutes from 9,082 Phase-1 articles
(1,927 failed/blocked and deferred to the browser list;
browser_links.csv held 2,845 links in total: 918 NYT/WSJ/Bloomberg links
1,927 Phase-1 failures).
4. Browser phase — Playwright driving real Google Chrome
Design (phase2_browser_big.py), shaped by the debugging in section 6:
Sequential by design (browsers are heavy; threading them would freeze the laptop)
Real Chrome, visible — the invisible test browser is detected by several sites
Extraction first: a page counts as scraped only when a real article title
  is found on it; alarm keywords in page code are not trusted (see 6.1)
A fresh page per link, full browser restart every 100 links, and
  every failure prints its reason — no silent zeros
Non-article URLs (BBC Sounds /audio/, /series/ pages fed in by the
  sitemap) are skipped up front and counted as skips, not failures
A write-check stops the run immediately if the CSV is open in another
  program (see 6.5)
Resume across runs, same as Phase 1
Pass
Scope
Result
Pass A
Ordinary Phase-1 failures (1,744 in the final long run: 149.7 min)
cumulative total reached 8,950
Pass B
NYT + WSJ, slower human pace (4.5–7.5 s waits)
+550 rows, 0 failed → 9,500
Pass C
Bloomberg (334 links), persistent profile, visible browser
Stopped deliberately — see section 5
5. Bloomberg — the honest limitation
Bloomberg is protected by DataDome. Every article shows an
"Are you a robot?" page with a Press & Hold human test. That test checks
not only the human but the browser itself; because the browser is driven by
code, the page refreshes the moment the hold starts and the test can never
be completed — verified by hand, twice. Solving CAPTCHAs automatically was
never attempted (project rule). Bloomberg's links therefore went to the
safety net (section 7) instead of full-text scraping. In project 1 this
challenge never appeared; protections change over time, and this is reported
as a limitation, not hidden.
Related hard walls met in this project: CNN's review section
(PermimeterX "Access denied" / Press & Hold) and NYT's slider check, which
appears when its guard heats up under repeated visits and cools down again
with time and a slower pace — Pass B succeeded after that cooldown.
6. Debugging log — five layers, each found by evidence
False "blocked" alarms. A keyword check (cloudflare, subscribe…)
   over the page's first bytes flagged NYT/WSJ as blocked even though the
   article was fully present. Fix: extract first, judge by the article.
Headless detection. The freshly installed Playwright's invisible
   browser was stopped (e.g. Cloudflare "Just a moment…") where real Chrome
   passed. Fix: drive real Google Chrome.
NYT's guard heats up. Repeated test runs in one evening escalated NYT
   to a hard "you are a robot" block (its page lists speed and a bot on the
   same IP as reasons). Fix: ordinary links first, NYT/WSJ last, slower pace,
   cooldown time.
Junk from the sitemap. The head of the browser queue was dead BBC
   podcast/series pages (404 pages whose heading the extractor picked up),
   and one reused browser page died mid-run, failing everything after it
   silently. Fix: skip non-article URL patterns, fresh page per link,
   browser restarts, printed failure reasons.
The Excel file lock. One full test produced "PermissionError ×24":
   the CSV was open in Excel, Windows locked it, and every row write failed
   while the pages themselves scraped fine. Fix: never open the CSV during
   a run; the script now checks writability before doing any browser work.
7. Safety net — RSS fallback (finish_fallback.py)
Run once, at the very end. Any link still missing from the CSV that has a
known title from its RSS feed or sitemap entry receives a metadata row
(title, author, published time; content empty). Links with no known title
are skipped — a row with nothing in it would be fabrication.
Result: +340 rows → final total 9,841.
8. Final accounting
Checkpoint
Rows
After threaded Phase 1
7,155
After browser Pass A (ordinary links)
8,950
After browser Pass B (NYT / WSJ)
9,500
After RSS safety net (final)
9,841
The 159 gap (10,000 − 9,841): discovered links for which no usable title
existed anywhere — dead sitemap entries and fully walled items. They were
excluded and are reported here rather than padded with duplicates.
9. Files
File
Role
config30.py
The 30 sources (feeds + domains), limits, output paths
discover_big.py
3-stage discovery (RSS → sitemap top-up → bonus)
sitemap_topup.py
robots.txt → sitemap index → article-URL collection
phase1_threaded.py
Threaded Phase 1 (12 workers, per-domain limit 2)
phase2_browser_big.py
Browser phase, Passes A/B/C, resumable
finish_fallback.py
RSS safety net (run once, at the end)
utils.py
Article extraction + block/CAPTCHA detection helpers
main_big.py
Entry point for discovery + Phase 1
output/articles_10000.csv
Final dataset — 9,841 rows
output/browser_links.csv
The 2,845 links routed to the browser phase
10. What I learned
Threading is not "more is better": the per-domain limit of 2 was the
  difference between a fast run and an IP ban.
A scraper's hardest bugs are not in the scraping code — they were a file
  open in Excel, a sitemap full of dead pages, and guards that react to
  speed. Each was found by making failures print their reasons instead of
  guessing.
Protections are alive: a method that worked yesterday (invisible browser,
  fast pace) can fail today. Cooldowns and slower, human-like pacing are
  part of the design, not a workaround.
An honest 9,841 with an explained gap is a stronger result than a
  fabricated 10,000.