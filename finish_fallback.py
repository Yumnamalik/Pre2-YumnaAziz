"""
finish_fallback.py - The safety net, exactly like project 1.

RUN THIS ONLY AT THE VERY END, after the browser phase has tried
everything it can. Any link in browser_links.csv that is STILL not
in articles_10000.csv gets a row built from the RSS/sitemap data we
already have (title, author, published time - content stays empty).

These rows are honest: they carry real metadata from the source's
own feed. They are NOT full-text articles, and the final summary
must say how many of them there are - never hide them.
"""
import csv
import os

from config30 import OUTPUT_CSV, BROWSER_LINKS_CSV

FIELDS = ["source", "url", "title", "content", "published_time", "author"]


def main():
    with open(BROWSER_LINKS_CSV, newline="", encoding="utf-8") as f:
        links = list(csv.DictReader(f))

    done = set()
    if os.path.exists(OUTPUT_CSV):
        with open(OUTPUT_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done.add(row.get("url", ""))

    added = 0
    with open(OUTPUT_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        for link in links:
            if link["url"] in done:
                continue
            title = (link.get("rss_title") or "").strip()
            if not title:
                continue  # no title known - a row with nothing is useless, skip honestly
            w.writerow({"source": link["source"], "url": link["url"],
                        "title": title, "content": "",
                        "published_time": link.get("rss_published", ""),
                        "author": link.get("rss_author", "")})
            done.add(link["url"])
            added += 1

    print(f"Fallback rows added: {added}")
    print(f"Total rows now in articles_10000.csv: {len(done)}")


if __name__ == "__main__":
    main()
