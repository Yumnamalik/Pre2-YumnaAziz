"""
check_100k.py - Audit the 100,000-article result (read-only).

Prints: total rows across the CSV parts, rows per source, rows with
empty/short content, rows missing author or published time, and the
row count in Postgres (if it is reachable). Compare the CSV total
with the Postgres total - they must match when both storages ran.
"""
import csv
from collections import Counter

from storage100 import Store, existing_parts, count_rows_in_parts


def main():
    parts = existing_parts()
    if not parts:
        print("No CSV parts found yet - run phase1_async.py first.")
        return
    total = 0
    per_source = Counter()
    empty_content = 0
    short_content = 0
    missing_author = 0
    missing_time = 0
    missing_title = 0
    for path in parts:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                total += 1
                per_source[row.get("source", "?")] += 1
                content = row.get("content", "")
                if not content.strip():
                    empty_content += 1
                elif len(content) < 200:
                    short_content += 1
                if not (row.get("author") or "").strip():
                    missing_author += 1
                if not (row.get("published_time") or "").strip():
                    missing_time += 1
                if not (row.get("title") or "").strip():
                    missing_title += 1
    # v6: fallback metadata rows have empty content and are NEVER counted
    # toward the 100,000. The honest target number is real articles only.
    real = total - empty_content
    print(f"CSV parts: {len(parts)} files, {total} rows")
    print(f"  Real articles (content non-empty): {real}")
    print(f"  Fallback/metadata rows (empty content): {empty_content}")
    print(f"  short content (<200 chars): {short_content}")
    print(f"  missing author: {missing_author}, missing published_time: {missing_time}, "
          f"missing title: {missing_title}")
    print("Per source:")
    for name, n in sorted(per_source.items(), key=lambda kv: -kv[1]):
        print(f"  {name}: {n}")
    store = Store()
    db_count = store.db_count()
    store.close()
    print(f"Postgres rows: {db_count if db_count is not None else 'not reachable (CSV-only)'}")
    if real >= 100000:
        print("Target reached: 100,000 real articles saved.")
    else:
        print(f"Target was 100,000 real articles - gap: {100000 - real} articles short. "
              "Add more sources and continue; do not pad the file.")


if __name__ == "__main__":
    main()
