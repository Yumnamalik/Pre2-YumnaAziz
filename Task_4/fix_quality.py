"""Fix the validation issues found in the preprocessed news data.

Version: 2026-10-28 rev 3. Changes vs rev 2: (1) the video-player strip
list gained the BBC notice sentences (found by a context sample of the
still-flagged rows in articles_fixed after the --limit 20 trial);
(2) the implausible-date rule was CORRECTED: the "before 1990" cutoff
was wrong (it nulled 787 genuine LA Times January-1985 archive
articles) and is removed. Only future dates and the year-1 sentinel
are nulled now.


This is the fixing stage that follows validate_quality.py. Validation
only diagnosed; this script repairs, under strict rules:

  - The raw `articles` table and the clean `articles_clean` table are
    NEVER modified. All fixed output goes to new tables.
  - Nothing is ever invented: no fabricated title, date, or content.
  - Nothing is silently deleted: discarded rows go to `fix_quarantine`
    with a reason, and every change carries a note in `fix_note`.
  - After fixing, the data is re-validated with the same rules from
    validate_quality.py, and the before/after counts are reported.

Fix policy, decided from the validation report and sample inspection
(2026-10-28). Each rule gets exactly the fix its evidence supports:

  TEXT_003 "enable javascript" (768 rows, DW News + Moneyweb, plus a
  BBC wording found later):
      The flag comes from video-player sentences embedded in
      otherwise real articles. The DW wording:
      "To view this video please enable JavaScript, and consider
      upgrading to a web browser that supports HTML5 video".
      The BBC wording (found 2026-10-28 by sampling the rows that
      were still flagged after the --limit 20 trial):
      "To play this video you need to enable JavaScript in your
      browser", usually followed by "This video can not be played".
      Fix: strip these exact sentences (all occurrences) from the
      content. No re-fetch needed.
  TEXT_003 "captcha" (20 rows):
      Sample inspection showed real articles ABOUT captcha topics
      (ClickFix attacks, Mechanical Turk, Opera anti-ClickFix).
      Fix: keep as-is, with a review note. These are false positives
      of substring matching, not block pages.
  TEXT_003 "page not found" (3 rows):
      Fix: re-fetch the URL. If the page now loads with real content,
      replace the content; otherwise keep the row with a note.
  TEXT_001 short titles (729 rows):
      Samples showed legitimate short titles: TechCrunch Startup
      Battlefield company names (396 rows), BBC Travel destination
      names, years, personal names, product codes. These are kept.
      Only fragment-like titles are re-fetched: titles starting with
      punctuation (". Terry", "& 2:") or numbered fragments
      ("1. Nato", "2.Post", "4.Knipl"). A re-fetch replaces the title
      only when the page gives a longer, real headline.
  TEXT_002 short content (2,385 rows):
      Fix: re-fetch the URL and re-extract. The new content replaces
      the old one only when it is at least 200 characters and longer
      than the old content. Genuinely short articles stay short, with
      a note saying the re-fetch confirmed it. Rows that only became
      short because boilerplate was stripped are included too: the
      length check runs on the post-strip content, not the original
      validation codes.
  TIME_002 unparseable time (99 rows):
      Fix: first try extra date formats offline; whatever is left is
      re-fetched for the page's publication-time meta tag. If neither
      works, the time stays missing.
  DUP_002 duplicate title+content signature (4 rows):
      Fix: keep the record with the longest content (ties: lowest id),
      move the others to `fix_quarantine` with a reason. This follows
      the lecture notebook's Exercise C policy.
  Implausible dates (extra check, NOT a notebook rule, stated openly):
      CORRECTED 2026-10-28: the original "before 1990" cutoff was
      wrong. The --limit 20 trial nulled 787 LA Times rows dated
      January 1985, but their archive URLs
      (latimes.com/archives/la-xpm-1985-01-...) and raw dates agree:
      they are genuine archive articles, and old dates are kept.
      Only two cases are nulled: a date later than tomorrow (it
      cannot be a publication date yet; the validation summary
      showed a future December 2026 date) and the year-1 sentinel
      (0001-01-01, a parsing default, not a date). Fix: set those
      to missing with a note. On re-validation these rows appear
      as TIME_002 (raw value present, no usable time), which is
      the honest state.
  Missing author / missing time (completeness gaps, NOT issues):
      NOT fixed here. Re-fetching roughly 30,000 pages for them is a
      separate, much bigger decision for the trainer.

Outputs, all in the database (no files):
  articles_fixed            - every clean row (minus discarded
                              duplicates) with fixed values plus a
                              `fix_note` column (NULL = unchanged).
  fix_quarantine            - discarded duplicate rows + reason.
  fix_summary               - one row: counts per fix action,
                              re-fetch outcomes, and before/after
                              disposition counts.
  fix_revalidation_results  - per-row disposition and issue codes
                              after fixing (same rules as validation).

Usage, from the project folder, with the Postgres password set:
    python fix_quality.py
    python fix_quality.py --skip-refetch   (offline fixes only)
    python fix_quality.py --limit 20       (test: re-fetch at most 20)

Requires validate_quality.py in the same folder (for re-validation).
Connection settings come from the environment, same as the other
scripts: PGHOST (default localhost), PGPORT (default 5432),
PGDATABASE (default newsdb), PGUSER (default postgres), PGPASSWORD.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import psycopg2

try:
    from validate_quality import validate_dataframe
except ImportError:
    print("ERROR: validate_quality.py must be in the same folder.")
    print("It is needed for the re-validation step after fixing.")
    sys.exit(1)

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
RESULTS_TABLE = "validation_results"

# Video-player notice sentences. Each is player UI text, never article
# prose. For each wording the WITH-period form comes first (so no
# stray ". ." is left behind), then the without-period form as a
# fallback for rows where the sentence has no trailing period.
BOILERPLATE_SENTENCES = [
    # DW News / Moneyweb wording (diagnosed 2026-10-28).
    "To view this video please enable JavaScript, and consider "
    "upgrading to a web browser that supports HTML5 video.",
    "To view this video please enable JavaScript, and consider "
    "upgrading to a web browser that supports HTML5 video",
    # BBC wording (found 2026-10-28 in articles_fixed context samples).
    "To play this video you need to enable JavaScript in your browser.",
    "To play this video you need to enable JavaScript in your browser",
    "This video can not be played",
]

# Backwards-compatible alias: the original single DW sentence.
JS_SENTENCE = BOILERPLATE_SENTENCES[1]

ERROR_PATTERNS = [
    r"access denied",
    r"enable javascript",
    r"captcha",
    r"robot check",
    r"403 forbidden",
    r"page not found",
]
ERROR_REGEX = re.compile("|".join(ERROR_PATTERNS), flags=re.I)

FRAGMENT_START = re.compile(r"^[^A-Za-z0-9]")
NUMBERED_FRAGMENT = re.compile(r"^\d+\.\s*\S")

EXTRA_TIME_FORMATS = [
    "%d %B %Y",
    "%B %d, %Y",
    "%d %b %Y",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%Y.%m.%d",
    "%d %B %Y %H:%M",
    "%B %d, %Y %H:%M",
    "%d %b %Y %H:%M",
]

MIN_CONTENT_CHARS = 200
MIN_TITLE_CHARS = 8

FETCH_CONCURRENCY = 50
FETCH_PER_DOMAIN = 2
FETCH_TIMEOUT = 20
FETCH_RETRIES = 2


# ---------------------------------------------------------------------------
# Pure helpers (unit-tested below)
# ---------------------------------------------------------------------------

def strip_boilerplate(text):
    """Remove the video-player sentences and tidy leftover spaces."""
    if not isinstance(text, str):
        return text
    cleaned = text
    for sentence in BOILERPLATE_SENTENCES:
        cleaned = cleaned.replace(sentence, "")
    cleaned = re.sub(r" {2,}", " ", cleaned).strip()
    return cleaned


def is_fragment_title(title):
    """True for titles that look like a cut-off fragment, not a title.

    Examples: ". Terry", "& 2:", "1. Nato", "2.Post", "4.Knipl".
    Years ("1963"), names ("Aalia"), and codes ("1DOC3", "2600hz")
    are NOT fragments and return False.
    """
    if not isinstance(title, str):
        return False
    title = title.strip()
    if not title:
        return False
    if FRAGMENT_START.match(title):
        return True
    if NUMBERED_FRAGMENT.match(title):
        return True
    return False


def parse_time_extra(raw):
    """Try extra date formats on a raw time string. NaT if none fit."""
    if raw is None:
        return pd.NaT
    text = str(raw).strip()
    if not text:
        return pd.NaT
    for fmt in EXTRA_TIME_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
            return pd.Timestamp(parsed, tz="UTC")
        except (ValueError, TypeError):
            continue
    return pd.NaT


def extract_from_html(html):
    """Extract title, publication time, and article text from a page.

    Title: og:title, else <title>, else first <h1>.
    Time: article:published_time / datePublished / publish-date meta.
    Content: <article> text, else all <p> texts joined.
    """
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")

    title = None
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = og_title["content"].strip()
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(" ", strip=True)

    published = None
    for key in ["article:published_time", "datePublished", "publish-date"]:
        tag = soup.find("meta", property=key) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            parsed = pd.to_datetime(tag["content"], errors="coerce", utc=True)
            if pd.notna(parsed):
                published = parsed
                break

    article = soup.find("article")
    if article:
        content = article.get_text(" ", strip=True)
    else:
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        content = " ".join(p for p in paragraphs if p)
    content = re.sub(r"\s+", " ", content).strip()
    content = strip_boilerplate(content)
    return {"title": title, "published_time": published, "content": content}


def run_unit_tests():
    """Tests for the fix helpers. Any failure stops the run."""
    assert strip_boilerplate(
        "Real sentence. " + JS_SENTENCE + " More real text."
    ) == "Real sentence. More real text."
    assert strip_boilerplate(
        "Real sentence. To play this video you need to enable "
        "JavaScript in your browser. This video can not be played "
        "More real text."
    ) == "Real sentence. More real text."
    assert strip_boilerplate("No boilerplate here.") == "No boilerplate here."
    assert is_fragment_title(". Terry")
    assert is_fragment_title("& 2:")
    assert is_fragment_title("1. Nato")
    assert is_fragment_title("2.Post")
    assert is_fragment_title("4.Knipl")
    assert not is_fragment_title("Armenia")
    assert not is_fragment_title("1963")
    assert not is_fragment_title("1DOC3")
    assert not is_fragment_title("2600hz")
    assert not is_fragment_title("Bounty")
    assert not is_fragment_title(None)
    assert pd.notna(parse_time_extra("20 October 2026"))
    assert pd.isna(parse_time_extra("yesterday maybe"))
    assert pd.isna(parse_time_extra(""))
    page = extract_from_html(
        "<html><head><title>Real Headline Here</title>"
        '<meta property="article:published_time" content="2026-10-20T10:00:00Z">'
        "</head><body><article><p>First paragraph of the article.</p>"
        "<p>Second paragraph here.</p></article></body></html>"
    )
    assert page["title"] == "Real Headline Here"
    assert pd.notna(page["published_time"])
    assert "First paragraph" in page["content"]
    print("All fix unit tests passed.")


# ---------------------------------------------------------------------------
# Offline fixes (no network)
# ---------------------------------------------------------------------------

def apply_offline_fixes(df, codes_map):
    """Apply every fix that needs no re-fetch.

    Returns (fixed_df, quarantine_rows, stats, refetch_needs) where
    refetch_needs maps article id -> set of needs among
    {"content", "title", "time", "page_not_found"}.
    """
    df = df.copy()
    df["fix_note"] = None
    # Normalize the timestamp column first: values arrive as strings
    # from some inputs and as datetimes from Postgres. Datetime dtype
    # keeps later Timestamp assignments (re-parse, re-fetch) safe.
    df["published_time"] = pd.to_datetime(
        df["published_time"], utc=True, errors="coerce"
    )
    stats = {
        "boilerplate_stripped": 0,
        "captcha_reviewed_kept": 0,
        "dup_discarded": 0,
        "time_reparsed": 0,
        "implausible_dates_nulled": 0,
        "short_titles_reviewed_kept": 0,
    }
    quarantine_rows = []
    refetch_needs = {}

    def note(article_id, text):
        idx = df.index[df["id"] == article_id]
        if len(idx):
            old = df.at[idx[0], "fix_note"]
            df.at[idx[0], "fix_note"] = text if old is None else old + "; " + text

    # TEXT_003: strip the video-player sentences everywhere they occur.
    has_sentence = df["content"].map(
        lambda v: isinstance(v, str)
        and any(s in v for s in BOILERPLATE_SENTENCES)
    )
    for article_id in df.loc[has_sentence, "id"]:
        note(int(article_id), "TEXT_003: stripped video-player boilerplate sentence")
    stats["boilerplate_stripped"] = int(has_sentence.sum())
    df.loc[has_sentence, "content"] = df.loc[has_sentence, "content"].map(strip_boilerplate)

    # TEXT_003 remaining: captcha mentions are legitimate articles, keep.
    still_error = df["content"].map(
        lambda v: isinstance(v, str) and bool(ERROR_REGEX.search(v))
    )
    for _, row in df[still_error].iterrows():
        content = row["content"]
        if re.search(r"page not found", content, flags=re.I):
            refetch_needs.setdefault(int(row["id"]), set()).add("page_not_found")
        else:
            note(
                int(row["id"]),
                "TEXT_003 reviewed: pattern is a legitimate mention, content kept",
            )
            stats["captcha_reviewed_kept"] += 1

    # DUP_002: keep the longest content, quarantine the rest.
    title_norm = df["title"].fillna("").astype(str).str.casefold().str.strip()
    content_norm = df["content"].fillna("").astype(str).str.casefold().str.strip()
    signatures = title_norm + "||" + content_norm
    df["_signature"] = signatures
    df["_content_len"] = df["content"].map(lambda v: len(v) if isinstance(v, str) else 0)
    discard_ids = []
    for signature, group in df.groupby("_signature"):
        if len(group) < 2:
            continue
        if (title_norm.loc[group.index] == "").all() and (
            content_norm.loc[group.index] == ""
        ).all():
            continue
        group_sorted = group.sort_values(["_content_len", "id"], ascending=[False, True])
        keeper = int(group_sorted.iloc[0]["id"])
        for _, row in group_sorted.iloc[1:].iterrows():
            discard_ids.append(int(row["id"]))
            record = row.drop(labels=["_signature", "_content_len", "fix_note"]).to_dict()
            record["fix_reason"] = (
                "DUP_002: duplicate title+content signature, kept id %d "
                "(longest content)" % keeper
            )
            quarantine_rows.append(record)
    stats["dup_discarded"] = len(discard_ids)
    if discard_ids:
        df = df[~df["id"].isin(discard_ids)].copy()

    # TIME_002: try extra formats on the raw string.
    parsed_time = pd.to_datetime(df["published_time"], utc=True, errors="coerce")
    for _, row in df.iterrows():
        codes = codes_map.get(int(row["id"]), "")
        if "TIME_002" not in codes:
            continue
        if pd.notna(parsed_time.loc[row.name]):
            continue
        reparsed = parse_time_extra(row["published_time_raw"])
        if pd.notna(reparsed):
            df.at[row.name, "published_time"] = reparsed
            note(int(row["id"]), "TIME_002: time re-parsed from raw value")
            stats["time_reparsed"] += 1
        else:
            refetch_needs.setdefault(int(row["id"]), set()).add("time")

    # Implausible dates (extra check, not a notebook rule). REVISED
    # 2026-10-28: the old "before 1990" cutoff was WRONG -- the trial
    # nulled 787 genuine LA Times January-1985 archive articles
    # (archive URLs and raw dates agree). Old dates are kept now.
    # Only future dates and the year-1 sentinel are nulled.
    parsed_time = pd.to_datetime(df["published_time"], utc=True, errors="coerce")
    tomorrow = pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)
    implausible = parsed_time.notna() & (
        (parsed_time.dt.year <= 1) | (parsed_time > tomorrow)
    )
    for article_id in df.loc[implausible, "id"]:
        note(
            int(article_id),
            "Implausible date removed (year-1 sentinel or in the future), set to missing",
        )
    stats["implausible_dates_nulled"] = int(implausible.sum())
    df.loc[implausible, "published_time"] = pd.NaT

    # TEXT_001: fragment-like titles go to re-fetch; the rest are kept.
    for _, row in df.iterrows():
        codes = codes_map.get(int(row["id"]), "")
        if "TEXT_001" not in codes:
            continue
        if is_fragment_title(row["title"]):
            refetch_needs.setdefault(int(row["id"]), set()).add("title")
        else:
            note(
                int(row["id"]),
                "TEXT_001 reviewed: short title is legitimate, kept",
            )
            stats["short_titles_reviewed_kept"] += 1

    # TEXT_002: any row whose content is short AFTER stripping goes
    # to re-fetch. This covers original TEXT_002 rows and rows that
    # only became short because boilerplate was stripped.
    content_len = df["content"].map(lambda v: len(v.strip()) if isinstance(v, str) else 0)
    for article_id in df.loc[content_len < MIN_CONTENT_CHARS, "id"]:
        refetch_needs.setdefault(int(article_id), set()).add("content")

    df = df.drop(columns=["_signature", "_content_len"], errors="ignore")
    # A row discarded as a duplicate may already sit in refetch_needs
    # (page-not-found needs are collected before deduplication).
    # Drop those ids: they no longer exist in the fixed data.
    live_ids = set(df["id"])
    refetch_needs = {
        k: v for k, v in refetch_needs.items() if k in live_ids
    }
    return df, quarantine_rows, stats, refetch_needs


# ---------------------------------------------------------------------------
# Online re-fetch
# ---------------------------------------------------------------------------

async def fetch_one(session, semaphores, url):
    """Fetch one page with retries. Returns HTML text or an error string."""
    from urllib.parse import urlparse

    import aiohttp

    host = urlparse(url).hostname or ""
    sem = semaphores.setdefault(host, asyncio.Semaphore(FETCH_PER_DOMAIN))
    last_error = "unknown error"
    for attempt in range(FETCH_RETRIES + 1):
        try:
            async with sem:
                async with session.get(
                    url,
                    timeout=aiohttp.ClientTimeout(total=FETCH_TIMEOUT),
                    allow_redirects=True,
                ) as response:
                    if response.status != 200:
                        return None, "HTTP %d" % response.status
                    return await response.text(), None
        except Exception as exc:  # noqa: BLE001 - report any fetch failure
            last_error = "%s: %s" % (type(exc).__name__, exc)
    return None, last_error


async def refetch_all(df, refetch_needs, limit):
    """Re-fetch every needed URL once and apply the fixes it supports."""
    import aiohttp

    ids = sorted(refetch_needs)
    if limit is not None:
        ids = ids[:limit]
    by_id = df.set_index("id")
    semaphores = {}
    stats = {
        "refetch_attempted": 0,
        "refetch_succeeded": 0,
        "refetch_failed": 0,
        "content_replaced": 0,
        "title_replaced": 0,
        "time_replaced": 0,
        "page_not_found_recovered": 0,
    }
    notes = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml",
    }
    connector = aiohttp.TCPConnector(limit=FETCH_CONCURRENCY)
    async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
        tasks = {}
        for article_id in ids:
            url = by_id.at[article_id, "news_url"]
            tasks[article_id] = asyncio.ensure_future(
                fetch_one(session, semaphores, url)
            )
        for count, article_id in enumerate(ids, start=1):
            html, error = await tasks[article_id]
            stats["refetch_attempted"] += 1
            if count % 500 == 0:
                print("Re-fetched %d / %d ..." % (count, len(ids)))
            if html is None:
                stats["refetch_failed"] += 1
                notes[article_id] = "Re-fetch failed (%s), values kept" % error
                continue
            stats["refetch_succeeded"] += 1
            page = extract_from_html(html)
            needs = refetch_needs[article_id]
            old = by_id.loc[article_id]
            actions = []
            if "content" in needs and page["content"]:
                old_len = len(old["content"]) if isinstance(old["content"], str) else 0
                if len(page["content"]) >= MIN_CONTENT_CHARS and len(page["content"]) > old_len:
                    by_id.at[article_id, "content"] = page["content"]
                    actions.append(
                        "TEXT_002: content re-fetched (%d -> %d chars)"
                        % (old_len, len(page["content"]))
                    )
                    stats["content_replaced"] += 1
            if "page_not_found" in needs and page["content"]:
                if len(page["content"]) >= MIN_CONTENT_CHARS and not ERROR_REGEX.search(
                    page["content"]
                ):
                    by_id.at[article_id, "content"] = page["content"]
                    actions.append("TEXT_003: page re-fetched, real content recovered")
                    stats["page_not_found_recovered"] += 1
            if "title" in needs and page["title"]:
                old_title = old["title"] if isinstance(old["title"], str) else ""
                if len(page["title"]) >= MIN_TITLE_CHARS and page["title"] != old_title:
                    by_id.at[article_id, "title"] = page["title"]
                    actions.append(
                        "TEXT_001: title re-fetched ('%s' -> '%s')"
                        % (old_title, page["title"])
                    )
                    stats["title_replaced"] += 1
            if "time" in needs and page["published_time"] is not None and pd.notna(
                page["published_time"]
            ):
                by_id.at[article_id, "published_time"] = page["published_time"]
                actions.append("TIME_002: time re-fetched from page meta tags")
                stats["time_replaced"] += 1
            if actions:
                notes[article_id] = "; ".join(actions)
            else:
                notes[article_id] = "Re-fetched, but no better value found, values kept"
    return by_id.reset_index(), notes, stats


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


FIXED_DDL = """
CREATE TABLE articles_fixed (
    id INTEGER,
    source TEXT,
    news_url TEXT,
    title TEXT,
    published_time TIMESTAMPTZ,
    author TEXT,
    content TEXT,
    content_length INTEGER,
    is_short BOOLEAN,
    missing_author BOOLEAN,
    missing_time BOOLEAN,
    is_duplicate_title BOOLEAN,
    fix_note TEXT
)
"""

QUARANTINE_DDL = """
CREATE TABLE fix_quarantine (
    id INTEGER,
    source TEXT,
    news_url TEXT,
    title TEXT,
    published_time TIMESTAMPTZ,
    published_time_raw TEXT,
    author TEXT,
    content TEXT,
    content_length INTEGER,
    is_short BOOLEAN,
    missing_author BOOLEAN,
    missing_time BOOLEAN,
    is_duplicate_title BOOLEAN,
    fix_reason TEXT
)
"""

SUMMARY_DDL = """
CREATE TABLE fix_summary (
    run_at TIMESTAMPTZ,
    input_rows INTEGER,
    fixed_rows INTEGER,
    quarantined_rows INTEGER,
    boilerplate_stripped INTEGER,
    captcha_reviewed_kept INTEGER,
    dup_discarded INTEGER,
    time_reparsed INTEGER,
    implausible_dates_nulled INTEGER,
    short_titles_reviewed_kept INTEGER,
    refetch_attempted INTEGER,
    refetch_succeeded INTEGER,
    refetch_failed INTEGER,
    content_replaced INTEGER,
    title_replaced INTEGER,
    time_replaced INTEGER,
    page_not_found_recovered INTEGER,
    dispositions_before TEXT,
    dispositions_after TEXT,
    issues_by_rule_after TEXT
)
"""

REVALIDATION_DDL = """
CREATE TABLE fix_revalidation_results (
    article_id INTEGER PRIMARY KEY,
    validation_disposition TEXT,
    validation_issue_count INTEGER,
    validation_issue_codes TEXT
)
"""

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
QUARANTINE_COLUMNS = [
    "id",
    "source",
    "news_url",
    "title",
    "published_time",
    "published_time_raw",
    "author",
    "content",
    "content_length",
    "is_short",
    "missing_author",
    "missing_time",
    "is_duplicate_title",
    "fix_reason",
]
SUMMARY_COLUMNS = [
    "run_at",
    "input_rows",
    "fixed_rows",
    "quarantined_rows",
    "boilerplate_stripped",
    "captcha_reviewed_kept",
    "dup_discarded",
    "time_reparsed",
    "implausible_dates_nulled",
    "short_titles_reviewed_kept",
    "refetch_attempted",
    "refetch_succeeded",
    "refetch_failed",
    "content_replaced",
    "title_replaced",
    "time_replaced",
    "page_not_found_recovered",
    "dispositions_before",
    "dispositions_after",
    "issues_by_rule_after",
]
REVALIDATION_COLUMNS = [
    "article_id",
    "validation_disposition",
    "validation_issue_count",
    "validation_issue_codes",
]


def refresh_flags(df):
    """Recompute the clean-table flags from the fixed values."""
    content = df["content"]
    content_len = content.map(lambda v: len(v) if isinstance(v, str) else 0)
    df["content_length"] = content_len
    df["is_short"] = content_len < MIN_CONTENT_CHARS
    df["missing_author"] = df["author"].map(
        lambda v: v is None or (isinstance(v, str) and not v.strip())
    )
    df["missing_time"] = pd.to_datetime(
        df["published_time"], utc=True, errors="coerce"
    ).isna()
    title_norm = df["title"].fillna("").astype(str).str.casefold().str.strip()
    df["is_duplicate_title"] = title_norm.duplicated(keep=False) & (title_norm != "")
    return df


def main():
    parser = argparse.ArgumentParser(description="Fix validation issues.")
    parser.add_argument(
        "--skip-refetch", action="store_true", help="offline fixes only"
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="re-fetch at most N URLs (test)"
    )
    args = parser.parse_args()

    run_unit_tests()
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, source, news_url, title, published_time, "
                "published_time_raw, author, content, content_length, "
                "is_short, missing_author, missing_time, is_duplicate_title "
                "FROM %s ORDER BY id" % INPUT_TABLE
            )
            columns = [desc[0] for desc in cur.description]
            df = pd.DataFrame(cur.fetchall(), columns=columns)
            cur.execute(
                "SELECT article_id, validation_disposition, "
                "validation_issue_codes FROM %s" % RESULTS_TABLE
            )
            result_rows = cur.fetchall()
            codes_map = {int(a): (c or "") for a, _, c in result_rows}
            before = {}
            for _, disposition, _ in result_rows:
                before[disposition.lower()] = before.get(disposition.lower(), 0) + 1
        print("Read %d rows from '%s'." % (len(df), INPUT_TABLE))
        if len(df) == 0 or not codes_map:
            print("Run validate_quality.py first: no validation results found.")
            return

        df, quarantine_rows, stats, refetch_needs = apply_offline_fixes(df, codes_map)
        print("Offline fixes done. Re-fetch needed for %d rows." % len(refetch_needs))

        refetch_stats = {
            "refetch_attempted": 0,
            "refetch_succeeded": 0,
            "refetch_failed": 0,
            "content_replaced": 0,
            "title_replaced": 0,
            "time_replaced": 0,
            "page_not_found_recovered": 0,
        }
        if refetch_needs and not args.skip_refetch:
            df, notes, refetch_stats = asyncio.run(
                refetch_all(df, refetch_needs, args.limit)
            )
            for article_id, text in notes.items():
                idx = df.index[df["id"] == article_id]
                if len(idx):
                    old = df.at[idx[0], "fix_note"]
                    df.at[idx[0], "fix_note"] = (
                        text if old is None else old + "; " + text
                    )
        elif refetch_needs:
            print("Skipped re-fetch (--skip-refetch): those rows keep old values.")

        df = refresh_flags(df)
        fixed_df = df[FIXED_COLUMNS].copy()

        # Re-validate the fixed data with the same rules.
        check_df = df[
            [
                "id",
                "source",
                "news_url",
                "title",
                "published_time",
                "published_time_raw",
                "author",
                "content",
            ]
        ].copy()
        results_after, issues_after, _, summary_after = validate_dataframe(check_df)
        print("")
        print("Re-validation after fixing:")
        print("  Dispositions: %s" % json.dumps(summary_after["dispositions"]))
        print("  Issues by rule: %s" % json.dumps(summary_after["issues_by_rule"]))
        print("")

        summary_row = {
            "run_at": datetime.now(timezone.utc),
            "input_rows": int(len(codes_map)),
            "fixed_rows": int(len(fixed_df)),
            "quarantined_rows": len(quarantine_rows),
            "boilerplate_stripped": stats["boilerplate_stripped"],
            "captcha_reviewed_kept": stats["captcha_reviewed_kept"],
            "dup_discarded": stats["dup_discarded"],
            "time_reparsed": stats["time_reparsed"],
            "implausible_dates_nulled": stats["implausible_dates_nulled"],
            "short_titles_reviewed_kept": stats["short_titles_reviewed_kept"],
            "refetch_attempted": refetch_stats["refetch_attempted"],
            "refetch_succeeded": refetch_stats["refetch_succeeded"],
            "refetch_failed": refetch_stats["refetch_failed"],
            "content_replaced": refetch_stats["content_replaced"],
            "title_replaced": refetch_stats["title_replaced"],
            "time_replaced": refetch_stats["time_replaced"],
            "page_not_found_recovered": refetch_stats["page_not_found_recovered"],
            "dispositions_before": json.dumps(before),
            "dispositions_after": json.dumps(summary_after["dispositions"]),
            "issues_by_rule_after": json.dumps(summary_after["issues_by_rule"]),
        }

        quarantine_df = pd.DataFrame(quarantine_rows, columns=QUARANTINE_COLUMNS)
        write_table(conn, "articles_fixed", fixed_df, FIXED_COLUMNS, FIXED_DDL)
        write_table(
            conn, "fix_quarantine", quarantine_df, QUARANTINE_COLUMNS, QUARANTINE_DDL
        )
        write_table(
            conn,
            "fix_summary",
            pd.DataFrame([summary_row]),
            SUMMARY_COLUMNS,
            SUMMARY_DDL,
        )
        write_table(
            conn,
            "fix_revalidation_results",
            results_after,
            REVALIDATION_COLUMNS,
            REVALIDATION_DDL,
        )
        conn.commit()
        print("Input tables were not modified.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
