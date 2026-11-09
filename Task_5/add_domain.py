"""Version: 2026-10-29 v1

Build the enriched table from the fixed data.

Reads articles_fixed (read-only, never modified) and creates a new table
articles_enriched with all fixed columns plus two new columns:
  - domain: extracted from news_url with a regex (filled by this script)
  - category: left NULL here, filled later by the Grok category script

Domain rule: take the host part of the URL, drop a leading "www.",
lowercase it, keep any other subdomain as-is.
Examples:
  https://www.bbc.com/news/world-123 -> bbc.com
  https://www.dawn.com/news/123        -> dawn.com
  https://news.sky.com/story/xyz      -> news.sky.com

Usage (from the project folder, with PGPASSWORD set):
  python add_domain.py --limit 20   (test run: builds a small table first)
  python add_domain.py              (full run: rebuilds the whole table)

A test run rebuilds the table with only N rows. Always run the full run
after the test so the final table holds all rows.
"""

import argparse
import os
import re
import sys

import psycopg2

DOMAIN_RE = re.compile(r"^(?:https?://)?(?:www\.)?([^/:?#\s]+)", re.IGNORECASE)

FIXED_COLUMNS = [
    "id",
    "source",
    "news_url",
    "title",
    "published_time",
    "author",
    "content",
    "content_length",
    "is_short",
    "missing_author",
    "missing_time",
    "is_duplicate_title",
    "fix_note",
]


def extract_domain(url):
    """Return the domain of a URL using regex, or None if it cannot be found."""
    if not url:
        return None
    match = DOMAIN_RE.match(url.strip())
    if not match:
        return None
    return match.group(1).lower()


def main():
    parser = argparse.ArgumentParser(description="Build articles_enriched with a domain column.")
    parser.add_argument("--limit", type=int, default=None,
                        help="Test mode: process only the first N rows.")
    args = parser.parse_args()

    if not os.environ.get("PGPASSWORD"):
        print("ERROR: PGPASSWORD is not set in this terminal window.")
        print("Set it first, then run this script again.")
        sys.exit(1)

    conn = psycopg2.connect(
        host=os.environ.get("PGHOST", "localhost"),
        port=os.environ.get("PGPORT", "5432"),
        dbname=os.environ.get("PGDATABASE", "newsdb"),
        user=os.environ.get("PGUSER", "postgres"),
    )
    conn.autocommit = False
    cur = conn.cursor()

    try:
        select_sql = (
            "SELECT " + ", ".join(FIXED_COLUMNS) +
            " FROM articles_fixed ORDER BY id"
        )
        if args.limit:
            select_sql += " LIMIT %s"
            cur.execute(select_sql, (args.limit,))
        else:
            cur.execute(select_sql)
        rows = cur.fetchall()
        print("Rows read from articles_fixed:", len(rows))
        if args.limit:
            print("TEST MODE: only", args.limit, "rows. Run without --limit for the full table.")

        cur.execute("DROP TABLE IF EXISTS articles_enriched")
        cur.execute("""
            CREATE TABLE articles_enriched (
                id INTEGER PRIMARY KEY,
                source TEXT,
                news_url TEXT,
                title TEXT,
                published_time TIMESTAMP,
                author TEXT,
                content TEXT,
                content_length INTEGER,
                is_short BOOLEAN,
                missing_author BOOLEAN,
                missing_time BOOLEAN,
                is_duplicate_title BOOLEAN,
                fix_note TEXT,
                domain TEXT,
                category TEXT
            )
        """)

        insert_sql = (
            "INSERT INTO articles_enriched (" + ", ".join(FIXED_COLUMNS) +
            ", domain, category) VALUES (" +
            ", ".join(["%s"] * (len(FIXED_COLUMNS) + 2)) + ")"
        )
        with_domain = 0
        without_domain = 0
        batch = []
        for row in rows:
            url = row[2]
            domain = extract_domain(url)
            if domain:
                with_domain += 1
            else:
                without_domain += 1
            batch.append(tuple(row) + (domain, None))
            if len(batch) >= 1000:
                cur.executemany(insert_sql, batch)
                batch = []
                print("Inserted so far:", with_domain + without_domain)
        if batch:
            cur.executemany(insert_sql, batch)

        conn.commit()
        print("Done. articles_enriched built.")
        print("Total rows:", len(rows))
        print("Rows with domain:", with_domain)
        print("Rows without domain (empty or unparseable URL):", without_domain)
        print("Input table articles_fixed was NOT modified.")

        cur.execute("""
            SELECT domain, COUNT(*) AS articles
            FROM articles_enriched
            WHERE domain IS NOT NULL
            GROUP BY domain
            ORDER BY articles DESC
            LIMIT 10
        """)
        print("Top 10 domains:")
        for domain, count in cur.fetchall():
            print(" ", domain, "-", count)
    except Exception as exc:
        conn.rollback()
        print("ERROR: the run failed, nothing was saved:", exc)
        sys.exit(1)
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
