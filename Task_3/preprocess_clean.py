"""Preprocessing: clean the scraped news dataset and save clean data to Postgres.

Pipeline follows the lecture notebook "Data Preprocessing for Scraped News
Articles" (LimeoX AI/ML Foundation Training):
  1. Ingestion    - read the raw table, preserve it untouched.
  2. Profiling    - count rows, missing values, and examples before changing
                    anything.
  3. Standardization - map source column names to canonical names.
  4. Validation   - check URL, title, and content rules.
  5. Deduplication - detect duplicate normalized titles.
  6. Cleaning     - strip HTML tags, decode entities, normalize Unicode
                    and whitespace.
  7. Quality assessment - flags and counts for every step.
  8. Export       - clean rows, rejected rows, and an audit report.

Rules, defined before the run (lecture principles):
- The raw table `articles` is NEVER modified. It is read only.
- A qualifying (clean) row must have: a valid http(s) URL, a non-empty
  title, and non-empty content. Any row failing one of these goes to
  `articles_rejected` with a reason. Rejected rows are never deleted.
- Missing author or missing/unparseable time never rejects a row. Such
  rows are kept and flagged only. Missing values are never replaced
  with the string "Unknown", and content is never fabricated.
- Raw values are preserved in `*_raw` columns next to the cleaned
  columns, so every transformation stays auditable.
- Duplicate normalized titles are flagged, not deleted, because the
  same story can legitimately appear from different sources.

Outputs, all in the same Postgres database as the raw table:
- articles_clean: one row per qualifying article.
- articles_rejected: one row per rejected article, with a reason.
- preprocessing_report.json: counts for every step (audit report).

Usage, from the project folder, with the Postgres password set:
    $env:PGPASSWORD = 'your-password'   (PowerShell, placeholder only)
    python preprocess_clean.py

Connection settings come from the environment, same as the scraping
scripts: PGHOST (default localhost), PGPORT (default 5432),
PGDATABASE (default newsdb), PGUSER (default postgres), PGPASSWORD.
If the database connection fails, the script stops with a clear
message and writes nothing.
"""

import html
import json
import os
import re
import sys
import unicodedata
from urllib.parse import urlparse

import numpy as np
import pandas as pd
import psycopg2

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "newsdb"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", ""),
}

RAW_TABLE = "articles"
CLEAN_TABLE = "articles_clean"
REJECTED_TABLE = "articles_rejected"
REPORT_FILE = "preprocessing_report.json"

# Content shorter than this is flagged as suspiciously short, not deleted.
SHORT_LIMIT = 200

# Whole-value placeholders that mean "missing". Applied only when the
# entire field value matches a token, never to substrings inside real text.
MISSING_TOKENS = {"", "n/a", "na", "null", "none", "nan", "-", "---"}

# Canonical field names from the lecture notebook. The scraper's `url`
# column maps to the notebook's `news_url`. Extra columns (id, source)
# are kept, not dropped.
REQUIRED_FIELDS = ["news_url", "title", "published_time", "author", "content"]

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Cleaning helpers (pure functions, no database access)
# ---------------------------------------------------------------------------

def is_missing_token(value):
    """True when the whole value is a known missing-value placeholder."""
    if value is None:
        return True
    if isinstance(value, float) and np.isnan(value):
        return True
    return str(value).strip().lower() in MISSING_TOKENS


def clean_text(value):
    """Clean one text field: entities, HTML tags, Unicode, whitespace.

    Returns None when the value is missing or becomes empty after
    cleaning. Nothing is invented: a missing value stays missing.
    """
    if is_missing_token(value):
        return None
    text = html.unescape(str(value))
    text = TAG_RE.sub(" ", text)
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\x00", "")
    text = WS_RE.sub(" ", text).strip()
    return text if text else None


def clean_url(value):
    """Clean a URL: strip surrounding whitespace only.

    The URL itself is never lowercased and tracking parameters are
    never removed, so the link stays exactly as scraped.
    """
    if is_missing_token(value):
        return None
    url = str(value).strip()
    return url if url else None


def is_valid_url(url):
    """True for http(s) URLs with a host name."""
    if not url:
        return False
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def normalize_title(title):
    """Normalized title used only for duplicate detection."""
    if title is None:
        return None
    return WS_RE.sub(" ", title.strip().lower())


def raw_as_text(value):
    """Raw value preserved for audit: original string, or None."""
    if value is None:
        return None
    if isinstance(value, float) and np.isnan(value):
        return None
    return value if isinstance(value, str) else str(value)


def parse_times(raw_series):
    """Parse raw time strings into UTC datetimes.

    Unparseable values become NaT (missing). Naive values, which carry
    no timezone, are read as UTC. The original string is always kept
    in the *_raw column, so no information is lost.

    format="mixed" is required: the scraped times use many different
    formats, and without it pandas 3 parses only the first format it
    sees and marks every other format as missing.
    """
    return pd.to_datetime(raw_series, utc=True, errors="coerce", format="mixed")


# ---------------------------------------------------------------------------
# Pipeline: raw DataFrame -> (clean DataFrame, rejected DataFrame, report)
# ---------------------------------------------------------------------------

def process_dataframe(df):
    """Run profiling, standardization, validation, dedup, and cleaning.

    Input columns: id, source, url, title, content, published_time,
    author (the raw `articles` table). Returns clean rows, rejected
    rows, and a report dictionary with a count for every step.
    """
    total = len(df)
    work = pd.DataFrame()
    work["id"] = df["id"]
    work["source"] = df["source"]

    # Standardization: scraper names -> canonical names, raw kept aside.
    work["news_url_raw"] = df["url"].map(raw_as_text)
    work["title_raw"] = df["title"].map(raw_as_text)
    work["published_time_raw"] = df["published_time"].map(raw_as_text)
    work["author_raw"] = df["author"].map(raw_as_text)
    work["content_raw"] = df["content"].map(raw_as_text)

    # Cleaning: cleaned columns live next to the raw columns.
    work["news_url"] = df["url"].map(clean_url)
    work["title"] = df["title"].map(clean_text)
    work["author"] = df["author"].map(clean_text)
    work["content"] = df["content"].map(clean_text)

    # Validation, in this order: a row failing several checks is counted
    # once, under the first failing check. Missing author or time is
    # not a rejection reason.
    reasons = pd.Series([None] * total, index=work.index, dtype=object)
    reasons = reasons.mask(work["content"].isna(), "empty_content")
    reasons = reasons.mask(
        reasons.isna() & ~work["news_url"].map(is_valid_url), "invalid_url"
    )
    reasons = reasons.mask(reasons.isna() & work["title"].isna(), "missing_title")
    work["reject_reason"] = reasons

    rejected = work[work["reject_reason"].notna()].copy()
    clean = work[work["reject_reason"].isna()].copy()

    rejected_by_reason = (
        rejected["reject_reason"].value_counts().to_dict() if len(rejected) else {}
    )

    # Quality flags on the accepted rows only.
    clean["content_length"] = clean["content"].str.len()
    clean["is_short"] = clean["content_length"] < SHORT_LIMIT
    clean["missing_author"] = clean["author"].isna()

    parsed = parse_times(clean["published_time_raw"])
    clean["published_time"] = parsed
    clean["time_parse_ok"] = parsed.notna()
    raw_time_missing = clean["published_time_raw"].map(is_missing_token)
    clean["missing_time"] = parsed.isna()
    unparseable_time = int(((~raw_time_missing) & parsed.isna()).sum())

    # Deduplication: flag rows sharing a normalized title, keep them all.
    norm_title = clean["title"].map(normalize_title)
    group_sizes = norm_title.groupby(norm_title).transform("size")
    clean["is_duplicate_title"] = group_sizes > 1
    duplicate_groups = int((group_sizes > 1).sum())

    clean_out = pd.DataFrame(
        {
            "id": clean["id"],
            "source": clean["source"],
            "news_url": clean["news_url"],
            "news_url_raw": clean["news_url_raw"],
            "title": clean["title"],
            "title_raw": clean["title_raw"],
            "published_time": clean["published_time"],
            "published_time_raw": clean["published_time_raw"],
            "author": clean["author"],
            "author_raw": clean["author_raw"],
            "content": clean["content"],
            "content_raw": clean["content_raw"],
            "content_length": clean["content_length"],
            "is_short": clean["is_short"],
            "missing_author": clean["missing_author"],
            "missing_time": clean["missing_time"],
            "time_parse_ok": clean["time_parse_ok"],
            "is_duplicate_title": clean["is_duplicate_title"],
        }
    )

    rejected_out = pd.DataFrame(
        {
            "id": rejected["id"],
            "source": rejected["source"],
            "url": rejected["news_url_raw"],
            "title": rejected["title_raw"],
            "published_time_raw": rejected["published_time_raw"],
            "author": rejected["author_raw"],
            "content": rejected["content_raw"],
            "reason": rejected["reject_reason"],
        }
    )

    report = {
        "total_read": int(total),
        "rejected_total": int(len(rejected_out)),
        "rejected_by_reason": {k: int(v) for k, v in rejected_by_reason.items()},
        "clean_total": int(len(clean_out)),
        "short_content": int(clean_out["is_short"].sum()) if len(clean_out) else 0,
        "missing_author": int(clean_out["missing_author"].sum())
        if len(clean_out)
        else 0,
        "missing_time_raw": int(raw_time_missing.sum()) if len(clean_out) else 0,
        "unparseable_time": unparseable_time,
        "missing_time_total": int(clean_out["missing_time"].sum())
        if len(clean_out)
        else 0,
        "duplicate_title_rows": duplicate_groups,
    }
    return clean_out, rejected_out, report


# ---------------------------------------------------------------------------
# Database input and output
# ---------------------------------------------------------------------------

def connect():
    """Connect to Postgres. Fail loudly, write nothing, on bad settings."""
    try:
        conn = psycopg2.connect(**DB_CONFIG, connect_timeout=10)
    except psycopg2.Error as exc:
        print("Postgres: NOT available (%s)." % exc)
        print("Check PGPASSWORD and that Postgres is running, then re-run.")
        print("Nothing was written.")
        sys.exit(1)
    print("Postgres: connected, database '%s'." % DB_CONFIG["dbname"])
    return conn


def read_raw(conn):
    """Read the raw table only. This function never writes anything."""
    query = (
        "SELECT id, source, url, title, content, published_time, author "
        "FROM %s ORDER BY id" % RAW_TABLE
    )
    with conn.cursor() as cur:
        cur.execute(query)
        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
    df = pd.DataFrame(rows, columns=columns)
    print("Read %d rows from '%s' (raw table untouched)." % (len(df), RAW_TABLE))
    return df


def to_db_value(value):
    """Convert a pandas value into a plain Python value for psycopg2."""
    if value is None:
        return None
    if isinstance(value, float) and np.isnan(value):
        return None
    if value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        if pd.isna(value):
            return None
        return value.to_pydatetime()
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    return value


def write_table(conn, table, df, columns, ddl):
    """Rebuild one derived table and insert all rows, in batches."""
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS %s" % table)
        cur.execute(ddl)
        placeholders = ", ".join(["%s"] * len(columns))
        insert = "INSERT INTO %s (%s) VALUES (%s)" % (
            table,
            ", ".join(columns),
            placeholders,
        )
        rows = [
            tuple(to_db_value(v) for v in row)
            for row in df[columns].itertuples(index=False)
        ]
        for start in range(0, len(rows), 1000):
            cur.executemany(insert, rows[start : start + 1000])
    print("Wrote %d rows to '%s'." % (len(rows), table))


CLEAN_DDL = """
CREATE TABLE articles_clean (
    id INTEGER,
    source TEXT,
    news_url TEXT,
    news_url_raw TEXT,
    title TEXT,
    title_raw TEXT,
    published_time TIMESTAMPTZ,
    published_time_raw TEXT,
    author TEXT,
    author_raw TEXT,
    content TEXT,
    content_raw TEXT,
    content_length INTEGER,
    is_short BOOLEAN,
    missing_author BOOLEAN,
    missing_time BOOLEAN,
    time_parse_ok BOOLEAN,
    is_duplicate_title BOOLEAN
)
"""

REJECTED_DDL = """
CREATE TABLE articles_rejected (
    id INTEGER,
    source TEXT,
    url TEXT,
    title TEXT,
    published_time_raw TEXT,
    author TEXT,
    content TEXT,
    reason TEXT
)
"""

CLEAN_COLUMNS = [
    "id",
    "source",
    "news_url",
    "news_url_raw",
    "title",
    "title_raw",
    "published_time",
    "published_time_raw",
    "author",
    "author_raw",
    "content",
    "content_raw",
    "content_length",
    "is_short",
    "missing_author",
    "missing_time",
    "time_parse_ok",
    "is_duplicate_title",
]

REJECTED_COLUMNS = [
    "id",
    "source",
    "url",
    "title",
    "published_time_raw",
    "author",
    "content",
    "reason",
]


def print_report(report):
    """Print the audit report, one line per step."""
    print("")
    print("Preprocessing report:")
    print("  Total read: %d" % report["total_read"])
    print("  Rejected total: %d" % report["rejected_total"])
    for reason, count in report["rejected_by_reason"].items():
        print("    %s: %d" % (reason, count))
    print("  Clean total: %d" % report["clean_total"])
    print("  Short content (<200 chars, flagged only): %d" % report["short_content"])
    print("  Missing author (flagged only): %d" % report["missing_author"])
    print("  Missing time in raw data: %d" % report["missing_time_raw"])
    print("  Unparseable time values: %d" % report["unparseable_time"])
    print("  Missing time total in clean table: %d" % report["missing_time_total"])
    print("  Duplicate-title rows (flagged only): %d" % report["duplicate_title_rows"])
    print("")


def main():
    conn = connect()
    try:
        df = read_raw(conn)
        if len(df) == 0:
            print("Raw table is empty. Nothing to clean.")
            return
        clean_df, rejected_df, report = process_dataframe(df)
        print_report(report)
        # One transaction: both tables commit together or not at all.
        write_table(conn, CLEAN_TABLE, clean_df, CLEAN_COLUMNS, CLEAN_DDL)
        write_table(conn, REJECTED_TABLE, rejected_df, REJECTED_COLUMNS, REJECTED_DDL)
        conn.commit()
        report_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), REPORT_FILE
        )
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
        print("Audit report saved to '%s'." % REPORT_FILE)
        print("Raw table '%s' was not modified." % RAW_TABLE)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
