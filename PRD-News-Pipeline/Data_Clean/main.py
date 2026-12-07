# main.py -- v2 (Data_Clean)
# PRD Step 2: Data Cleaning.
# Input : Scraper_Data/scrapped_data.csv (50,000 balanced rows)
# Output: Clean_Data/clean_data.csv + Clean_Data/summary.json
#
# What it does:
#   1. Drops rows with an empty title or empty content.
#   2. Cleans title and content (HTML tags, scripts, extra whitespace,
#      encoding problems) -> title_clean / content_clean. Originals kept.
#   3. Drops exact duplicate articles (same content) and duplicate
#      URLs (same origin), keeping the first copy.
#   4. Validates URLs (must start with http/https).
#   5. Standardizes published_time to ISO format where parseable.
#   6. Flags (never deletes for) missing author / missing time.
#   7. Writes a summary.json with received / removed / duplicates /
#      missing-field / valid counts.
#
# Usage (from the project root, in env_pycaret):
#   python Data_Clean\main.py

import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import clean_text, clean_url  # noqa: E402

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")


def main():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    in_csv = cfg["input_csv"]
    out_csv = cfg["output_csv"]
    out_json = cfg["summary_json"]
    min_chars = cfg.get("min_content_chars", 200)

    print(f"Loading {in_csv} ...")
    df = pd.read_csv(in_csv)
    received = len(df)
    print(f"Received {received} rows.")

    # --- 1. Empty title or content ------------------------------------
    df["title"] = df["title"].fillna("").astype(str)
    df["content"] = df["content"].fillna("").astype(str)
    empty_mask = (df["title"].str.strip() == "") | \
        (df["content"].str.strip() == "")
    n_empty = int(empty_mask.sum())
    df = df[~empty_mask].copy()
    print(f"Dropped {n_empty} rows with empty title or content.")

    # --- 2. Clean text --------------------------------------------------
    df["title_clean"] = df["title"].apply(clean_text)
    df["content_clean"] = df["content"].apply(clean_text)
    df["content_length"] = df["content_clean"].str.len()

    short_mask = df["content_length"] < min_chars
    n_short = int(short_mask.sum())
    df = df[~short_mask].copy()
    print(f"Dropped {n_short} rows with cleaned content under "
          f"{min_chars} characters.")

    # --- 3. Duplicates ---------------------------------------------------
    n_before = len(df)
    df = df.drop_duplicates(subset=["content_clean"], keep="first")
    n_dup_content = n_before - len(df)
    n_before = len(df)
    df = df.drop_duplicates(subset=["origin"], keep="first")
    n_dup_url = n_before - len(df)
    print(f"Dropped {n_dup_content} duplicate-content rows and "
          f"{n_dup_url} duplicate-URL rows.")

    # --- 4. URL validation ------------------------------------------------
    df["origin"] = df["origin"].fillna("").astype(str).apply(clean_url)
    bad_url = ~df["origin"].str.startswith("http")
    n_bad_url = int(bad_url.sum())
    df = df[~bad_url].copy()
    print(f"Dropped {n_bad_url} rows with an invalid URL.")

    # --- 5. Standardize dates --------------------------------------------
    # utc=True matters: the top-up articles carry timezone-aware
    # timestamps ("...+00:00") while the old data is timezone-naive.
    # Without utc=True pandas returns an object column for the mixed
    # input and the .dt accessor below crashes (seen 2026-11-27).
    # With utc=True everything parses to UTC datetimes.
    df["published_time_parsed"] = pd.to_datetime(
        df["published_time"], format="mixed", utc=True, errors="coerce"
    )
    n_bad_time = int(df["published_time_parsed"].isna().sum())
    df["published_time"] = df["published_time_parsed"].dt.strftime(
        "%Y-%m-%dT%H:%M:%S"
    )
    df = df.drop(columns=["published_time_parsed"])
    print(f"Standardized dates; {n_bad_time} rows have no parseable time "
          f"(kept, flagged).")

    # --- 6. Missing-field flags (kept, never filled with 'Unknown') -------
    df["missing_author"] = df["author"].isna() | \
        (df["author"].astype(str).str.strip() == "")
    df["missing_time"] = df["published_time"].isna()
    n_missing_author = int(df["missing_author"].sum())
    n_missing_time = int(df["missing_time"].sum())

    df = df.reset_index(drop=True)
    valid = len(df)
    print(f"Valid rows remaining: {valid} (of {received} received).")

    # --- 7. Write outputs --------------------------------------------------
    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    df.to_csv(out_csv, index=False)
    print(f"Saved {out_csv}: {valid} rows.")

    summary = {
        "records_received": int(received),
        "removed_empty_title_or_content": n_empty,
        "removed_short_content": n_short,
        "duplicates_removed_content": int(n_dup_content),
        "duplicates_removed_url": int(n_dup_url),
        "removed_invalid_url": n_bad_url,
        "records_with_missing_author": n_missing_author,
        "records_with_missing_time": n_missing_time,
        "valid_records_remaining": int(valid),
        "cleaning_operations": [
            "dropped empty title/content rows",
            "cleaned HTML tags, scripts and extra whitespace "
            "(title_clean, content_clean)",
            "dropped cleaned content under "
            f"{min_chars} characters",
            "dropped exact duplicate content (keep first)",
            "dropped duplicate URLs (keep first)",
            "dropped invalid URLs",
            "standardized published_time to ISO format",
            "flagged missing author/time (kept, not filled)",
        ],
    }
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_json}.")
    print("Done.")


if __name__ == "__main__":
    main()
# main.py -- v2 (Data_Clean)
# PRD Step 2: Data Cleaning.
# Input : Scraper_Data/scrapped_data.csv (50,000 balanced rows)
# Output: Clean_Data/clean_data.csv + Clean_Data/summary.json
#
# What it does:
#   1. Drops rows with an empty title or empty content.
#   2. Cleans title and content (HTML tags, scripts, extra whitespace,
#      encoding problems) -> title_clean / content_clean. Originals kept.
#   3. Drops exact duplicate articles (same content) and duplicate
#      URLs (same origin), keeping the first copy.
#   4. Validates URLs (must start with http/https).
#   5. Standardizes published_time to ISO format where parseable.
#   6. Flags (never deletes for) missing author / missing time.
#   7. Writes a summary.json with received / removed / duplicates /
#      missing-field / valid counts.
#
# Usage (from the project root, in env_pycaret):
#   python Data_Clean\main.py

import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import clean_text, clean_url  # noqa: E402

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")


def main():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    in_csv = cfg["input_csv"]
    out_csv = cfg["output_csv"]
    out_json = cfg["summary_json"]
    min_chars = cfg.get("min_content_chars", 200)

    print(f"Loading {in_csv} ...")
    df = pd.read_csv(in_csv)
    received = len(df)
    print(f"Received {received} rows.")

    # --- 1. Empty title or content ------------------------------------
    df["title"] = df["title"].fillna("").astype(str)
    df["content"] = df["content"].fillna("").astype(str)
    empty_mask = (df["title"].str.strip() == "") | \
        (df["content"].str.strip() == "")
    n_empty = int(empty_mask.sum())
    df = df[~empty_mask].copy()
    print(f"Dropped {n_empty} rows with empty title or content.")

    # --- 2. Clean text --------------------------------------------------
    df["title_clean"] = df["title"].apply(clean_text)
    df["content_clean"] = df["content"].apply(clean_text)
    df["content_length"] = df["content_clean"].str.len()

    short_mask = df["content_length"] < min_chars
    n_short = int(short_mask.sum())
    df = df[~short_mask].copy()
    print(f"Dropped {n_short} rows with cleaned content under "
          f"{min_chars} characters.")

    # --- 3. Duplicates ---------------------------------------------------
    n_before = len(df)
    df = df.drop_duplicates(subset=["content_clean"], keep="first")
    n_dup_content = n_before - len(df)
    n_before = len(df)
    df = df.drop_duplicates(subset=["origin"], keep="first")
    n_dup_url = n_before - len(df)
    print(f"Dropped {n_dup_content} duplicate-content rows and "
          f"{n_dup_url} duplicate-URL rows.")

    # --- 4. URL validation ------------------------------------------------
    df["origin"] = df["origin"].fillna("").astype(str).apply(clean_url)
    bad_url = ~df["origin"].str.startswith("http")
    n_bad_url = int(bad_url.sum())
    df = df[~bad_url].copy()
    print(f"Dropped {n_bad_url} rows with an invalid URL.")

    # --- 5. Standardize dates --------------------------------------------
    # utc=True matters: the top-up articles carry timezone-aware
    # timestamps ("...+00:00") while the old data is timezone-naive.
    # Without utc=True pandas returns an object column for the mixed
    # input and the .dt accessor below crashes (seen 2026-11-27).
    # With utc=True everything parses to UTC datetimes.
    df["published_time_parsed"] = pd.to_datetime(
        df["published_time"], format="mixed", utc=True, errors="coerce"
    )
    n_bad_time = int(df["published_time_parsed"].isna().sum())
    df["published_time"] = df["published_time_parsed"].dt.strftime(
        "%Y-%m-%dT%H:%M:%S"
    )
    df = df.drop(columns=["published_time_parsed"])
    print(f"Standardized dates; {n_bad_time} rows have no parseable time "
          f"(kept, flagged).")

    # --- 6. Missing-field flags (kept, never filled with 'Unknown') -------
    df["missing_author"] = df["author"].isna() | \
        (df["author"].astype(str).str.strip() == "")
    df["missing_time"] = df["published_time"].isna()
    n_missing_author = int(df["missing_author"].sum())
    n_missing_time = int(df["missing_time"].sum())

    df = df.reset_index(drop=True)
    valid = len(df)
    print(f"Valid rows remaining: {valid} (of {received} received).")

    # --- 7. Write outputs --------------------------------------------------
    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    df.to_csv(out_csv, index=False)
    print(f"Saved {out_csv}: {valid} rows.")

    summary = {
        "records_received": int(received),
        "removed_empty_title_or_content": n_empty,
        "removed_short_content": n_short,
        "duplicates_removed_content": int(n_dup_content),
        "duplicates_removed_url": int(n_dup_url),
        "removed_invalid_url": n_bad_url,
        "records_with_missing_author": n_missing_author,
        "records_with_missing_time": n_missing_time,
        "valid_records_remaining": int(valid),
        "cleaning_operations": [
            "dropped empty title/content rows",
            "cleaned HTML tags, scripts and extra whitespace "
            "(title_clean, content_clean)",
            "dropped cleaned content under "
            f"{min_chars} characters",
            "dropped exact duplicate content (keep first)",
            "dropped duplicate URLs (keep first)",
            "dropped invalid URLs",
            "standardized published_time to ISO format",
            "flagged missing author/time (kept, not filled)",
        ],
    }
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_json}.")
    print("Done.")


if __name__ == "__main__":
    main()
