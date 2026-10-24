Big Project: 10,000 Articles, 30 Sources - with Threading
First understand the design (2 minutes)
What is threading? In the first project there was only ONE bank
counter - one article, then wait, then the next. That is why 1,000
articles took about 2.5 hours. In this project there are 12 counters
(MAX_WORKERS=12) - 12 articles download at the same time. My own test:
20 articles sequentially = 10-11 seconds, threaded = 1.9 seconds.
About 5-6 times faster.
But one protection: PER_DOMAIN_LIMIT = 2. At most 2 articles from
ONE website at the same time. Why? If all 12 workers jump on one site
at once, the site reads it as an attack and BLOCKS us. The 12 workers
spread across 30 sites - fast, and still safe.
The truth about 10,000: 10000/30 = about 333 per source. But every
source's RSS ceiling is different (one gives 350, another only 100).
After the discovery run, each source's real number will appear on
screen - whatever is low must be reported honestly, exactly as it is.
Never fake a count. (For the low sources, the next step later is
sitemap discovery.)
Time estimate: The old way would take about 25 hours for 10,000
articles. With threading, the Phase 1 part should normally finish in
2-4 hours. The 3 browser sources (NYT, WSJ, Bloomberg) will run
separately and sequentially.
What each file does
File
Job
config30.py
The 30 sources + the threading settings
discover_big.py
Reads all ~118 RSS feeds in parallel with threads
phase1_threaded.py
THE main new thing: 12 workers + per-site gate (2) + resume
utils.py
Same as the first project (extracts title/content) - unchanged
main_big.py
Runs everything
output/browser_links.csv
Links of the browser sources - saved for later
Resume feature: If the program stops in the middle, running it
again skips the articles already present in the CSV. Work continues
from where it stopped. This was essential for a 10,000-article run.
Steps to run
Keep this folder separate from the old project - do not touch the
   old one. Open THIS folder in VS Code.
In the terminal, first go inside the folder that contains the files,
   then: pip install -r requirements.txt
First test run: python main_big.py
QUICK_TEST is already True = only 5 articles per source.
Read the discovery list: how many each source gave.
If everything is fine, set QUICK_TEST = False in main_big.py -
   and SAVE the file (an X on the tab = saved, a dot = unsaved).
Full run: python main_big.py
Progress prints after every 200 articles.
If you must stop it, press Ctrl+C - running it again resumes.
At the end, your file will be output/articles_10000.csv.
Two lines for the trainer
"This time I used threading: 12 workers work at the same time, but
at most 2 on one website - so I get speed without getting blocked.
The sequential way would have taken about 25 hours for 10,000
articles; threading brings it down to a few hours."