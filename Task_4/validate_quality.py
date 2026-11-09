"""Data validation and quality assessment for the preprocessed news data.

Follows the lecture notebook "Data Validation & Quality Engineering
for Scraped News" (LimeoX), adapted from its CSV demo to this
project's Postgres tables:

  1. Preprocessing versus validation - validation only checks, it
     never transforms the input. This script changes nothing in the
     input table.
  2. Load the dataset - input is the preprocessed table
     `articles_clean` (the previous notebook's clean output).
  3. Data contract - required and optional columns, thresholds,
     and known error patterns, all in CONTRACT below.
  4. Schema validation - required columns must exist; a missing
     required column fails the run instead of being silently made up.
  5. Row-level issues - every issue has a stable rule ID, a severity
     (ERROR, WARNING, INFO), the affected row and field, and a message.
  6. Required fields and types, 7. URL and domain, 8. timestamps,
     9. content quality, 10. duplicates - one rule section each.
  11. Dataset-level quality metrics - issues by severity and rule,
      distinct affected rows, and per-column completeness.
  12. Dispositions - ACCEPT (no issues), WARNING (non-fatal issues),
      QUARANTINE (fatal rules FIELD_001 or URL_001).
  13. Unit tests - the notebook's tests run before any database
      write; a failed test stops the run.
  14. Validation summary - one summary row for the run.
  15. Export - the notebook writes CSV files; this project keeps
      everything in the database instead, as requested:
      validation_issues, validation_results, validation_completeness,
      validation_summary, plus three views (validation_accepted,
      validation_warning, validation_quarantine) that read from the
      results without duplicating the article text.

Column mapping (notebook name -> this project's clean table):
  news_url_clean  -> news_url
  title_clean     -> title
  content_clean   -> content
  published_at_utc -> published_time (already a timestamp; the raw
                     string in published_time_raw is used to tell
                     "missing" apart from "present but unparseable")
  author_clean    -> author
  domain          -> not stored separately (INFO, see skipped rules)
  scraped_at_utc  -> not stored (INFO, see skipped rules)

Skipped rules, stated openly instead of faked:
  URL_002 (stored domain versus URL hostname) - no stored domain
  column exists, so there is nothing to compare against.
  TIME_001 / TIME_003 (scrape timestamp rules) - no scrape timestamp
  was ever saved by the scraper, so neither rule can run.
  TYPE_001 can only fire on non-text values; Postgres already types
  these columns as text, so it is checked and expected to be zero.

Important expectation, stated before the run: the input here is
already the cleaned table, so the fatal rules (missing required
field, invalid URL) should find nothing and QUARANTINE should be
zero. That is not a broken script: the equivalent quarantine step
already happened during preprocessing, when 913 empty-content rows
went to articles_rejected. The live result of this run is the
WARNING versus ACCEPT split and the completeness metrics.

Usage, from the project folder, with the Postgres password set:
    $env:PGPASSWORD = 'your-password'   (PowerShell, placeholder only)
    python validate_quality.py

Connection settings come from the environment, same as the other
scripts: PGHOST (default localhost), PGPORT (default 5432),
PGDATABASE (default newsdb), PGUSER (default postgres), PGPASSWORD.
If the database connection fails, the script stops with a clear
message and writes nothing. The input tables are never modified.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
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

INPUT_TABLE = "articles_clean"

# Data contract (notebook section 3), with this project's column names.
CONTRACT = {
    "required_columns": ["news_url", "title", "content"],
    "optional_columns": ["published_time", "author", "domain", "scraped_at"],
    "min_title_chars_warning": 8,
    "min_content_chars_warning": 200,
    "known_error_patterns": [
        r"access denied",
        r"enable javascript",
        r"captcha",
        r"robot check",
        r"403 forbidden",
        r"page not found",
    ],
}

# Fatal rules from the notebook: any of these quarantines the row.
FATAL_RULES = {"FIELD_001", "URL_001"}

# Whole-value placeholders that mean "missing" (same set as the
# preprocessing script, so both stages agree on what counts as missing).
MISSING_TOKENS = {"", "n/a", "na", "null", "none", "nan", "-", "---"}

ERROR_REGEX = re.compile(
    "|".join(CONTRACT["known_error_patterns"]), flags=re.I
)


# ---------------------------------------------------------------------------
# Validation helpers (notebook sections 5 and 13)
# ---------------------------------------------------------------------------

def is_missing(value):
    """True for None, NaN, or a blank/whitespace-only string."""
    if value is None:
        return True
    if isinstance(value, float) and np.isnan(value):
        return True
    return isinstance(value, str) and not value.strip()


def is_missing_token(value):
    """True when the whole value is a known missing-value placeholder."""
    if is_missing(value):
        return True
    return str(value).strip().lower() in MISSING_TOKENS


def is_valid_http_url(value):
    """Notebook rule: plausible HTTP(S) URL whose hostname has a dot."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlparse(value.strip())
        hostname = parsed.hostname or ""
        return parsed.scheme.lower() in {"http", "https"} and "." in hostname
    except Exception:
        return False


def blank_mask(series):
    """Boolean mask: True where the value is missing or blank."""
    missing = series.isna()
    present = series[~missing]
    blank = present.map(lambda v: isinstance(v, str) and not v.strip())
    out = missing.copy()
    out.loc[blank[blank].index] = True
    return out.fillna(False)


def run_unit_tests():
    """Notebook section 13 tests. Any failure stops the run."""

    def test_valid_url():
        assert is_valid_http_url("https://example.com/story/1")
        assert is_valid_http_url("http://news.example.org/")
        assert not is_valid_http_url("not-a-url")
        assert not is_valid_http_url("ftp://example.com/file")
        assert not is_valid_http_url(None)

    def test_missing_detection():
        assert is_missing(None)
        assert is_missing(np.nan)
        assert is_missing("   ")
        assert not is_missing("Article title")

    def test_timestamp_parsing():
        assert pd.notna(
            pd.to_datetime("2026-10-27T09:30:00Z", errors="coerce", utc=True)
        )
        assert pd.isna(
            pd.to_datetime("yesterday maybe", errors="coerce", utc=True)
        )

    def test_disposition():
        assert disposition_for(["FIELD_001"]) == "QUARANTINE"
        assert disposition_for(["URL_001"]) == "QUARANTINE"
        assert disposition_for(["TEXT_002"]) == "WARNING"
        assert disposition_for([]) == "ACCEPT"

    test_valid_url()
    test_missing_detection()
    test_timestamp_parsing()
    test_disposition()
    print("All validation unit tests passed.")


def disposition_for(rule_ids):
    """Notebook section 12 policy."""
    if any(rule in FATAL_RULES for rule in rule_ids):
        return "QUARANTINE"
    if rule_ids:
        return "WARNING"
    return "ACCEPT"


# ---------------------------------------------------------------------------
# Pipeline: clean DataFrame -> results, issues, completeness, summary
# ---------------------------------------------------------------------------

def validate_schema(df):
    """Notebook section 4. Returns dataset-level issues (may be empty)."""
    issues = []
    if df.columns.duplicated().any():
        duplicates = df.columns[df.columns.duplicated()].tolist()
        issues.append(
            {
                "rule_id": "SCHEMA_001",
                "severity": "ERROR",
                "scope": "dataset",
                "article_id": None,
                "field": None,
                "message": "Duplicate column names: %s" % duplicates,
            }
        )
    for col in CONTRACT["required_columns"]:
        if col not in df.columns:
            issues.append(
                {
                    "rule_id": "SCHEMA_002",
                    "severity": "ERROR",
                    "scope": "dataset",
                    "article_id": None,
                    "field": col,
                    "message": "Missing required column: %s" % col,
                }
            )
    for col in CONTRACT["optional_columns"]:
        # Map the notebook's optional names to this project's columns.
        present = {
            "published_time": "published_time" in df.columns,
            "author": "author" in df.columns,
            "domain": False,
            "scraped_at": False,
        }[col]
        if not present:
            issues.append(
                {
                    "rule_id": "SCHEMA_003",
                    "severity": "INFO",
                    "scope": "dataset",
                    "article_id": None,
                    "field": col,
                    "message": "Optional column not present: %s" % col,
                }
            )
    return issues


def validate_dataframe(df):
    """Run every rule section and return results, issues, metrics."""
    schema_issues = validate_schema(df)
    schema_errors = [i for i in schema_issues if i["severity"] == "ERROR"]
    if schema_errors:
        raise ValueError(
            "Schema validation failed: %s"
            % "; ".join(i["message"] for i in schema_errors)
        )

    issues = list(schema_issues)
    article_ids = df["id"]

    def add_rule_issues(rule_id, severity, mask, field, message):
        """One issue row per flagged article, in rule-section order."""
        for article_id in article_ids[mask]:
            issues.append(
                {
                    "rule_id": rule_id,
                    "severity": severity,
                    "scope": "row",
                    "article_id": int(article_id),
                    "field": field,
                    "message": message,
                }
            )

    # Section 6: required fields and data types.
    for field in CONTRACT["required_columns"]:
        mask = blank_mask(df[field])
        add_rule_issues(
            "FIELD_001",
            "ERROR",
            mask,
            field,
            "Required field '%s' is missing or blank." % field,
        )
    for field in ["title", "content", "author"]:
        if field in df.columns:
            mask = df[field].map(
                lambda v: v is not None
                and not (isinstance(v, float) and np.isnan(v))
                and not isinstance(v, str)
            )
            add_rule_issues(
                "TYPE_001",
                "WARNING",
                mask,
                field,
                "Expected text value, found a non-text value.",
            )

    # Section 7: URL validation. URL_002 is skipped: no stored domain
    # column exists to compare the hostname against.
    url = df["news_url"]
    url_present = ~blank_mask(url)
    url_valid = url.map(is_valid_http_url)
    add_rule_issues(
        "URL_001",
        "ERROR",
        url_present & ~url_valid,
        "news_url",
        "URL is not a plausible HTTP(S) URL with a hostname.",
    )

    # Section 8: timestamps. No scrape timestamp was ever saved, so
    # TIME_001 and TIME_003 cannot run. TIME_002 uses the raw string:
    # present and not a missing token, but no parsed timestamp.
    parsed_time = pd.to_datetime(df["published_time"], utc=True, errors="coerce")
    raw_time_missing = df["published_time_raw"].map(is_missing_token)
    add_rule_issues(
        "TIME_002",
        "WARNING",
        (~raw_time_missing) & parsed_time.isna(),
        "published_time",
        "Timestamp is present but cannot be parsed.",
    )

    # Section 9: content quality and extraction-failure checks.
    title = df["title"]
    title_short = title.map(
        lambda v: isinstance(v, str) and v.strip() != ""
        and len(v.strip()) < CONTRACT["min_title_chars_warning"]
    )
    add_rule_issues(
        "TEXT_001",
        "WARNING",
        title_short,
        "title",
        "Title is shorter than %d characters."
        % CONTRACT["min_title_chars_warning"],
    )
    content = df["content"]
    content_short = content.map(
        lambda v: isinstance(v, str) and v.strip() != ""
        and len(v.strip()) < CONTRACT["min_content_chars_warning"]
    )
    add_rule_issues(
        "TEXT_002",
        "WARNING",
        content_short,
        "content",
        "Content is shorter than %d characters."
        % CONTRACT["min_content_chars_warning"],
    )
    content_error = content.map(
        lambda v: isinstance(v, str) and bool(ERROR_REGEX.search(v))
    )
    add_rule_issues(
        "TEXT_003",
        "WARNING",
        content_error,
        "content",
        "Content may be a block, CAPTCHA, or access-error response.",
    )

    # Section 10: duplicates. Reported only, never auto-deleted.
    valid_url_mask = url_valid
    repeated_url = valid_url_mask & url.duplicated(keep=False)
    add_rule_issues(
        "DUP_001",
        "WARNING",
        repeated_url,
        "news_url",
        "URL occurs more than once; inspect duplicate versus article update.",
    )
    title_norm = title.fillna("").astype(str).str.casefold().str.strip()
    content_norm = content.fillna("").astype(str).str.casefold().str.strip()
    signatures = title_norm + "||" + content_norm
    signature_mask = signatures.duplicated(keep=False) & (
        (title_norm != "") | (content_norm != "")
    )
    add_rule_issues(
        "DUP_002",
        "WARNING",
        signature_mask,
        "title/content",
        "Title/body signature repeats; inspect before deduplication.",
    )

    issues_df = pd.DataFrame(
        issues,
        columns=["rule_id", "severity", "scope", "article_id", "field", "message"],
    )

    # Section 12: dispositions, one row per input article.
    row_issues = (
        issues_df[issues_df["scope"] == "row"]
        .groupby("article_id", sort=False)["rule_id"]
        .apply(list)
    )
    dispositions = []
    for article_id in article_ids:
        rules = row_issues.get(int(article_id), [])
        dispositions.append(
            {
                "article_id": int(article_id),
                "validation_disposition": disposition_for(rules),
                "validation_issue_count": len(rules),
                "validation_issue_codes": ";".join(rules),
            }
        )
    results_df = pd.DataFrame(dispositions)

    # Section 11: dataset-level metrics.
    row_issue_rows = issues_df[issues_df["scope"] == "row"]
    if row_issue_rows.empty:
        by_severity, by_rule, affected_rows = {}, {}, 0
    else:
        by_severity = {
            str(k): int(v)
            for k, v in row_issue_rows.groupby("severity").size().items()
        }
        by_rule = {
            str(k): int(v)
            for k, v in row_issue_rows.groupby("rule_id").size().items()
        }
        affected_rows = int(row_issue_rows["article_id"].nunique())

    completeness_rows = []
    for col in ["news_url", "title", "content", "published_time", "author", "source"]:
        if col not in df.columns:
            continue
        if col == "published_time":
            non_missing = int(parsed_time.notna().sum())
        else:
            non_missing = int(df[col].notna().sum())
        missing = int(len(df) - non_missing)
        completeness_rows.append(
            {
                "column_name": col,
                "non_missing": non_missing,
                "missing": missing,
                "completeness_pct": round(non_missing / len(df) * 100, 2)
                if len(df)
                else None,
            }
        )
    completeness_df = pd.DataFrame(completeness_rows)

    summary = {
        "input_rows": int(len(df)),
        "input_columns": int(len(df.columns)),
        "total_issues": int(len(row_issue_rows)),
        "affected_rows": affected_rows,
        "issues_by_severity": by_severity,
        "issues_by_rule": by_rule,
        "dispositions": {
            "accept": int(
                (results_df["validation_disposition"] == "ACCEPT").sum()
            ),
            "warning": int(
                (results_df["validation_disposition"] == "WARNING").sum()
            ),
            "quarantine": int(
                (results_df["validation_disposition"] == "QUARANTINE").sum()
            ),
        },
        "published_min": parsed_time.min(),
        "published_max": parsed_time.max(),
        "skipped_rules": [
            "URL_002 (no stored domain column)",
            "TIME_001/TIME_003 (no scrape timestamp column)",
        ],
    }
    return results_df, issues_df, completeness_df, summary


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


def read_input(conn):
    """Read the preprocessed table only. Never writes anything."""
    query = (
        "SELECT id, source, news_url, title, published_time, "
        "published_time_raw, author, content "
        "FROM %s ORDER BY id" % INPUT_TABLE
    )
    with conn.cursor() as cur:
        cur.execute(query)
        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
    df = pd.DataFrame(rows, columns=columns)
    print("Read %d rows from '%s' (input table untouched)." % (len(df), INPUT_TABLE))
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


ISSUES_DDL = """
CREATE TABLE validation_issues (
    rule_id TEXT,
    severity TEXT,
    scope TEXT,
    article_id INTEGER,
    field TEXT,
    message TEXT
)
"""

RESULTS_DDL = """
CREATE TABLE validation_results (
    article_id INTEGER PRIMARY KEY,
    validation_disposition TEXT,
    validation_issue_count INTEGER,
    validation_issue_codes TEXT
)
"""

COMPLETENESS_DDL = """
CREATE TABLE validation_completeness (
    column_name TEXT,
    non_missing INTEGER,
    missing INTEGER,
    completeness_pct NUMERIC
)
"""

SUMMARY_DDL = """
CREATE TABLE validation_summary (
    run_at TIMESTAMPTZ,
    input_rows INTEGER,
    input_columns INTEGER,
    total_issues INTEGER,
    affected_rows INTEGER,
    accept_count INTEGER,
    warning_count INTEGER,
    quarantine_count INTEGER,
    issues_by_severity TEXT,
    issues_by_rule TEXT,
    published_min TIMESTAMPTZ,
    published_max TIMESTAMPTZ,
    skipped_rules TEXT
)
"""

ISSUES_COLUMNS = ["rule_id", "severity", "scope", "article_id", "field", "message"]
RESULTS_COLUMNS = [
    "article_id",
    "validation_disposition",
    "validation_issue_count",
    "validation_issue_codes",
]
COMPLETENESS_COLUMNS = [
    "column_name",
    "non_missing",
    "missing",
    "completeness_pct",
]
SUMMARY_COLUMNS = [
    "run_at",
    "input_rows",
    "input_columns",
    "total_issues",
    "affected_rows",
    "accept_count",
    "warning_count",
    "quarantine_count",
    "issues_by_severity",
    "issues_by_rule",
    "published_min",
    "published_max",
    "skipped_rules",
]


def print_summary(summary):
    """Print the validation summary, one line per measure."""
    print("")
    print("Validation summary:")
    print("  Input rows: %d" % summary["input_rows"])
    print("  Total issues: %d" % summary["total_issues"])
    print("  Affected rows: %d" % summary["affected_rows"])
    print("  Issues by severity: %s" % json.dumps(summary["issues_by_severity"]))
    print("  Issues by rule: %s" % json.dumps(summary["issues_by_rule"]))
    print("  Dispositions: %s" % json.dumps(summary["dispositions"]))
    print("  Published range: %s to %s" % (summary["published_min"], summary["published_max"]))
    print("  Skipped rules: %s" % "; ".join(summary["skipped_rules"]))
    print("")


def main():
    run_unit_tests()
    conn = connect()
    try:
        df = read_input(conn)
        if len(df) == 0:
            print("Input table is empty. Nothing to validate.")
            return
        results_df, issues_df, completeness_df, summary = validate_dataframe(df)
        print_summary(summary)
        # One transaction: all outputs commit together or not at all.
        write_table(conn, "validation_issues", issues_df, ISSUES_COLUMNS, ISSUES_DDL)
        write_table(conn, "validation_results", results_df, RESULTS_COLUMNS, RESULTS_DDL)
        write_table(
            conn,
            "validation_completeness",
            completeness_df,
            COMPLETENESS_COLUMNS,
            COMPLETENESS_DDL,
        )
        summary_df = pd.DataFrame(
            [
                {
                    "run_at": datetime.now(timezone.utc),
                    "input_rows": summary["input_rows"],
                    "input_columns": summary["input_columns"],
                    "total_issues": summary["total_issues"],
                    "affected_rows": summary["affected_rows"],
                    "accept_count": summary["dispositions"]["accept"],
                    "warning_count": summary["dispositions"]["warning"],
                    "quarantine_count": summary["dispositions"]["quarantine"],
                    "issues_by_severity": json.dumps(summary["issues_by_severity"]),
                    "issues_by_rule": json.dumps(summary["issues_by_rule"]),
                    "published_min": summary["published_min"],
                    "published_max": summary["published_max"],
                    "skipped_rules": "; ".join(summary["skipped_rules"]),
                }
            ]
        )
        write_table(conn, "validation_summary", summary_df, SUMMARY_COLUMNS, SUMMARY_DDL)
        with conn.cursor() as cur:
            for disposition, view in [
                ("ACCEPT", "validation_accepted"),
                ("WARNING", "validation_warning"),
                ("QUARANTINE", "validation_quarantine"),
            ]:
                cur.execute("DROP VIEW IF EXISTS %s" % view)
                cur.execute(
                    "CREATE VIEW %s AS "
                    "SELECT c.*, r.validation_disposition, "
                    "r.validation_issue_count, r.validation_issue_codes "
                    "FROM articles_clean c "
                    "JOIN validation_results r ON r.article_id = c.id "
                    "WHERE r.validation_disposition = '%s'" % (view, disposition)
                )
                print("View '%s' ready (no data duplicated)." % view)
        conn.commit()
        print("Input tables were not modified.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
