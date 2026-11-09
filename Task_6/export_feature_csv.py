"""Export the enriched news dataset from Postgres to a single CSV file.

Version: 2026-10-30 v1

Reads only the `articles_enriched` table (fixed data + domain +
category). The raw `articles` table and the other working tables are
never touched, and nothing is written back to the database.

Why this script exists: the feature engineering notebook reads a CSV
file (DATA_PATH = "news_data.csv"), but the data lives in Postgres.
Beekeeper can download only the rows shown in one query, so this
script exports the rows in one command, with column names the
notebook already understands.

Exported columns (notebook-friendly names):
    id, source, title, article_text, url, domain, author,
    published_at, category

Name mapping from the database columns:
    news_url       -> url
    content        -> article_text
    published_time -> published_at
    domain         -> domain (already present in articles_enriched)
    category       -> category (still NULL for rows the Groq run
                      has not reached yet; that is expected and
                      does not matter for the beginner level,
                      which uses no target column)

There is no scraped_at column in the database, so it is not
exported. The notebook fills a missing column with NA itself, so
this causes no error.

Usage, from the project folder, with the Postgres password set:
    $env:PGPASSWORD = 'your-password'   (PowerShell, placeholder only)
    python export_feature_csv.py

Optional arguments:
    --output news_data.csv   (default output file name, matches the
                              notebook DATA_PATH)
    --limit 5000             (export only the first N rows, useful
                              for practising on a sample first)

Connection settings come from the environment, same as the scraping
and preprocessing scripts: PGHOST (default localhost),
PGPORT (default 5432), PGDATABASE (default newsdb),
PGUSER (default postgres), PGPASSWORD.

Rows are streamed in batches of 1000, so the whole table is never
held in memory at once. Before exporting, the script checks that
every needed database column exists in articles_enriched and stops
with a clear message if one is missing. The script prints the
exported row count at the end; compare it with 100085, the
verified enriched total.
"""

import argparse
import csv
import os
import sys

# psycopg2 is imported inside main() so that --help works even on a
# machine where the database driver is not installed yet.

DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "newsdb"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", ""),
}

# Database column -> CSV column name.
COLUMN_MAP = [
    ("id", "id"),
    ("source", "source"),
    ("title", "title"),
    ("content", "article_text"),
    ("news_url", "url"),
    ("domain", "domain"),
    ("author", "author"),
    ("published_time", "published_at"),
    ("category", "category"),
]

EXPECTED_TOTAL = 100085
BATCH_SIZE = 1000


def main():
    parser = argparse.ArgumentParser(
        description="Export articles_enriched from Postgres to CSV "
                    "for the feature engineering notebook."
    )
    parser.add_argument(
        "--output",
        default="news_data.csv",
        help="Output CSV file name (default: news_data.csv, matches "
             "the notebook DATA_PATH).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Export only the first N rows (omit for the full table).",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit <= 0:
        print("Error: --limit must be a positive number.")
        return 1

    try:
        import psycopg2
    except ImportError:
        print("Error: psycopg2 is not installed in this Python.")
        print("Install it with: pip install psycopg2-binary")
        return 1

    try:
        conn = psycopg2.connect(**DB_CONFIG)
    except Exception as exc:
        print("Postgres: NOT available (%s)." % exc)
        print("Set PGPASSWORD in this terminal window, then run again.")
        print("Nothing was exported.")
        return 1

    db_columns = [db for db, _ in COLUMN_MAP]
    csv_columns = [csv_name for _, csv_name in COLUMN_MAP]

    try:
        with conn.cursor() as cur:
            # Check the table columns first, so a renamed column is
            # reported clearly instead of failing halfway through.
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'articles_enriched'"
            )
            actual = {row[0] for row in cur.fetchall()}
            missing = [c for c in db_columns if c not in actual]
            if missing:
                print("Error: these columns were not found in "
                      "articles_enriched: %s" % ", ".join(missing))
                print("Send this list back so the mapping can be "
                      "corrected. Nothing was exported.")
                return 1

        query = (
            "SELECT " + ", ".join(db_columns) + " "
            "FROM articles_enriched ORDER BY id ASC"
        )
        if args.limit is not None:
            query += " LIMIT %s"

        written = 0
        with conn.cursor(name="export_feature") as cur:
            if args.limit is not None:
                cur.execute(query, (args.limit,))
            else:
                cur.execute(query)
            with open(args.output, "w", newline="",
                      encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(csv_columns)
                while True:
                    rows = cur.fetchmany(BATCH_SIZE)
                    if not rows:
                        break
                    writer.writerows(rows)
                    written += len(rows)
    except Exception as exc:
        print("Export failed: %s" % exc)
        print("Rows written before the failure: %d" % written)
        return 1
    finally:
        conn.close()

    print("Exported %d rows to '%s'." % (written, args.output))
    if args.limit is None:
        print("Expected enriched total: %d." % EXPECTED_TOTAL)
        if written != EXPECTED_TOTAL:
            print("Warning: the count does not match %d. "
                  "Check that you are connected to the newsdb "
                  "database." % EXPECTED_TOTAL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
