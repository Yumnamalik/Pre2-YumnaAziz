"""
main_big.py - Main program of the 10,000-article threaded project.

Flow:
  1. Discovery (all RSS feeds read in parallel with threading)
  2. Phase 1 sources (27 sources) -> THREADED scraping -> articles_10000.csv
  3. The browser sources (NYT, WSJ, Bloomberg) have their links saved
     to a separate file - they will be scraped later with the old
     sequential browser method (threading browsers eats too much RAM).

Keep QUICK_TEST = True for the first test run: only 5 articles per source.
When everything looks right, set it to False for the full run.
(And always SAVE the file after changing it - the old lesson:
a dot on the tab means unsaved, an X means saved.)
"""
import csv
import os

from config30 import SOURCES, OUTPUT_CSV, BROWSER_LINKS_CSV, TARGET_PER_SOURCE
from discover_big import discover_all
from phase1_threaded import run_threaded

QUICK_TEST = False
TEST_PER_SOURCE = 5


def main():
    limit = TEST_PER_SOURCE if QUICK_TEST else TARGET_PER_SOURCE
    by_source = discover_all(limit_per_source=limit)

    phase1_articles, browser_articles = [], []
    phase_of = {s["name"]: s["phase"] for s in SOURCES}
    for name, arts in by_source.items():
        if phase_of[name] == 1:
            phase1_articles.extend(arts)
        else:
            browser_articles.extend(arts)

    print(f"\nArticles for Phase 1 (threaded): {len(phase1_articles)}")
    written, failed = run_threaded(phase1_articles, OUTPUT_CSV)
    print(f"Left for the browser phases (including failed): {len(browser_articles) + len(failed)}")

    os.makedirs(os.path.dirname(BROWSER_LINKS_CSV), exist_ok=True)
    with open(BROWSER_LINKS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["source", "url", "rss_title", "rss_author", "rss_published"])
        w.writeheader()
        for a in browser_articles + failed:
            w.writerow({k: a.get(k, "") for k in
                        ["source", "url", "rss_title", "rss_author", "rss_published"]})
    print(f"Browser links saved to: {BROWSER_LINKS_CSV}")
    print(f"Your main file is: {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
