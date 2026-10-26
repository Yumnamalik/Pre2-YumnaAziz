"""
finish_fallback100.py - The safety net, exactly like Projects 1 and 2.

RUN THIS ONLY AT THE VERY END, after the browser phase has tried
everything it can. Any link in browser_links.csv that is STILL not
saved gets a row built from the RSS/sitemap data we already have
(title, author, published time - content stays empty).

These rows are honest: they carry real metadata from the source's
own feed. They are NOT full-text articles, and the final summary
must say how many of them there are - never hide them.
Rows go to BOTH storages (CSV parts + Postgres) via storage100.py.
"""
import csv

from config100 import BROWSER_LINKS_CSV, TARGET_ROWS
from storage100 import Store


def main():
    store = Store()
    already = len(store.load_done_urls())
    if already >= TARGET_ROWS:
        print(f"Target of {TARGET_ROWS} already reached ({already} saved) - "
              "fallback not needed.")
        store.close()
        return
    print("WARNING: fallback rows are METADATA, not articles. They are never "
          "counted toward the 100,000-article target. If the article count "
          "is still short after this, add more sources - do not pad.")
    with open(BROWSER_LINKS_CSV, newline="", encoding="utf-8") as f:
        links = list(csv.DictReader(f))

    done = store.load_done_urls()
    batch, added = [], 0
    for link in links:
        if link["url"] in done:
            continue
        title = (link.get("rss_title") or "").strip()
        if not title:
            continue  # no title known - a row with nothing is useless, skip honestly
        batch.append({"source": link["source"], "url": link["url"],
                      "title": title, "content": "",
                      "published_time": link.get("rss_published", ""),
                      "author": link.get("rss_author", "")})
        done.add(link["url"])
        added += 1
        if len(batch) >= 200:
            store.write_batch(batch)
            batch = []
    if batch:
        store.write_batch(batch)

    total = len(store.load_done_urls())
    db_count = store.db_count()
    store.close()
    print(f"Fallback rows added: {added}")
    print(f"Total rows now saved: {total} (Postgres: {db_count})")


if __name__ == "__main__":
    main()
