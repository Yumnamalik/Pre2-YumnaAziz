# select_balanced_50k.py -- v6
# Step 1 of the PRD pipeline: pick a BALANCED 50,000-article subset from
# the already-scraped news data (articles_enriched, 100,085 rows).
#
# Why balance matters: the full data is 57% politics. A politics-heavy
# sample makes clusters collapse (earlier PCA work showed clusters then
# follow language and source style, not topic). So the sample caps the
# big categories and keeps all of the small ones.
#
# The existing category column is used ONLY to balance the sample. It is
# NOT a label: the CSV below drops it, and the final labels will come
# from the clusters themselves (PRD Step 7).
#
# Filters (applied before sampling):
#   - English only (langdetect on title + content, seed 0).
#   - Content at least 200 characters (drops short / boilerplate rows).
# Sampling: seed 42, caps per category (see CATEGORY_CAPS). The three
# smallest categories are taken in full; Technology is capped at
# 11,000 (v6: after the top-up, energy reached ~10,200, so a lower
# Technology cap keeps politics and Technology even too -- expected
# mix ~ politics 12,200 / Technology 11,000 / health 10,500 /
# energy 10,100 / Market 8,200, max/min ratio ~1.5x, down from 6.4x
# before the top-up and 18.7x in the original data).
# The FULL fix happens at training time (oversampling + class weights
# make the training classes exactly equal -- see the project plan).
#
# BUFFER NOTE (v2): run with --target 52000, not 50000. Cleaning drops
# ~1,500 duplicate-content rows, so selecting 52,000 leaves ~50,500
# after cleaning -- above the PRD minimum of 50,000 valid articles.
#
# Output: <out-dir>/scrapped_data.csv + <out-dir>/summary.json
# (PRD Step 1 expected output, folder Scraper_Data).
#
# Usage (run in env_pycaret, new terminal needs PGPASSWORD again):
#   python select_balanced_50k.py
#   python select_balanced_50k.py --target 50000 --out-dir Scraper_Data
#   python select_balanced_50k.py --csv articles_enriched.csv --target 500

import argparse
import json
import os
import sys

import pandas as pd

TARGET_DEFAULT = 50000
MIN_CONTENT_CHARS = 200
RANDOM_SEED = 42

# Caps per category. None (999999) means: take all available rows.
CATEGORY_CAPS = {
    "energy": 999999,
    "Market/Stock": 999999,
    "health": 999999,
    "Technology": 11000,
    "politics": 999999,
}


def load_from_postgres(limit=0):
    """Load id, title, content, category and metadata from Postgres."""
    import psycopg2

    conn = psycopg2.connect(
        host="localhost", port=5432, dbname="newsdb", user="postgres"
    )
    query = (
        "SELECT id, title, content, category, published_time, author, "
        "news_url, domain FROM articles_enriched "
        "WHERE category IS NOT NULL ORDER BY id ASC"
    )
    if limit:
        query += " LIMIT %s"
        df = pd.read_sql(query, conn, params=(limit,))
    else:
        df = pd.read_sql(query, conn)
    conn.close()
    return df


def load_from_csv(path, limit=0):
    """Load the same columns from a CSV file (fallback / testing)."""
    df = pd.read_csv(path)
    if limit:
        df = df.head(limit)
    return df


def is_english(text):
    """True if langdetect says the text is English; True on any error
    (never drop a row just because detection failed)."""
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0
        return detect(text[:500]) == "en"
    except Exception:
        return True


def main():
    parser = argparse.ArgumentParser(
        description="Select a balanced 50k subset from scraped news data."
    )
    parser.add_argument("--target", type=int, default=TARGET_DEFAULT,
                        help="Number of articles to select (default 50000).")
    parser.add_argument("--csv", default=None,
                        help="Optional CSV input instead of Postgres.")
    parser.add_argument("--limit", type=int, default=0,
                        help="Optional row limit for testing.")
    parser.add_argument("--topup-csv", action="append", default=None,
                        help="Optional extra CSV (topup_raw.csv, "
                        "topup_market.csv, ...) merged into the pool "
                        "before filtering. Repeat the flag for each "
                        "file. Its category is source-based (see "
                        "topup_scraper.py).")
    parser.add_argument("--out-dir", default="Scraper_Data",
                        help="Output folder (default Scraper_Data).")
    args = parser.parse_args()

    if args.csv:
        print(f"Loading from CSV: {args.csv}")
        df = load_from_csv(args.csv, args.limit)
    else:
        print("Loading from Postgres (articles_enriched)...")
        df = load_from_postgres(args.limit)
    if args.topup_csv:
        for path in args.topup_csv:
            print(f"Merging top-up CSV: {path}")
            topup = pd.read_csv(path)
            n_topup = len(topup)
            df = pd.concat([df, topup], ignore_index=True)
            # Same URL twice (top-up re-scraped an old article)? Keep
            # the Postgres copy, drop the top-up copy.
            before = len(df)
            df = df.drop_duplicates(subset=["news_url"], keep="first")
            print(f"Top-up added {n_topup} rows; "
                  f"{before - len(df)} were already in the pool.")
    total_in = len(df)
    print(f"Loaded {total_in} rows.")

    # --- Filter 1: content long enough -------------------------------
    df["content_len"] = df["content"].astype(str).str.len()
    short_mask = df["content_len"] < MIN_CONTENT_CHARS
    n_short = int(short_mask.sum())
    df = df[~short_mask].copy()
    print(f"Dropped {n_short} rows with content shorter than "
          f"{MIN_CONTENT_CHARS} characters.")

    # --- Filter 2: English only --------------------------------------
    print("Detecting language (this takes a few minutes for 100k rows)...")
    df["text_for_lang"] = (
        df["title"].astype(str) + " " + df["content"].astype(str)
    )
    keep = []
    for i, text in enumerate(df["text_for_lang"]):
        keep.append(is_english(text))
        if (i + 1) % 10000 == 0:
            print(f"  ... {i + 1} rows checked")
    df["is_english"] = keep
    n_non_english = int((~df["is_english"]).sum())
    df = df[df["is_english"]].copy()
    print(f"Dropped {n_non_english} non-English rows.")

    # --- Balanced sampling --------------------------------------------
    print(f"Rows after filters: {len(df)}")
    print("Available per category:")
    available = df["category"].value_counts()
    for cat, count in available.items():
        print(f"  {cat}: {count}")

    selected_parts = []
    remaining = args.target
    # Smallest categories first, so they are taken in full. (Note:
    # value_counts() sorts descending, so sort ascending here.)
    for cat in available.sort_values().index:
        if remaining <= 0:
            break
        pool = df[df["category"] == cat]
        cap = CATEGORY_CAPS.get(cat, 999999)
        take = min(len(pool), cap, remaining)
        if take > 0:
            selected_parts.append(
                pool.sample(n=take, random_state=RANDOM_SEED)
            )
            remaining -= take
    selected = pd.concat(selected_parts, ignore_index=True)
    # If still short (small categories exhausted), top up from the
    # biggest remaining pools.
    if len(selected) < args.target:
        rest = df[~df["id"].isin(selected["id"])]
        need = args.target - len(selected)
        if len(rest) > 0:
            extra = rest.sample(n=min(need, len(rest)),
                                random_state=RANDOM_SEED)
            selected = pd.concat([selected, extra], ignore_index=True)
            print(f"Topped up with {len(extra)} extra rows.")
    selected = selected.sample(frac=1, random_state=RANDOM_SEED)
    selected = selected.reset_index(drop=True)
    print(f"Selected {len(selected)} rows (target {args.target}).")

    # --- Write outputs --------------------------------------------------
    os.makedirs(args.out_dir, exist_ok=True)
    out_csv = os.path.join(args.out_dir, "scrapped_data.csv")
    out_json = os.path.join(args.out_dir, "summary.json")

    # The category column is dropped from the CSV: it was only a
    # sampling aid, not a label. Counts are kept in summary.json.
    sampled_counts = selected["category"].value_counts().to_dict()
    out_df = selected.rename(columns={
        "news_url": "origin",
        "domain": "source",
    })
    out_df["description"] = ""
    cols = ["id", "title", "source", "origin", "content",
            "published_time", "author", "description"]
    out_df = out_df[cols]
    out_df.to_csv(out_csv, index=False)
    print(f"Saved {out_csv}: {len(out_df)} rows.")

    summary = {
        "total_loaded": int(total_in),
        "dropped_short_content": n_short,
        "dropped_non_english": n_non_english,
        "rows_after_filters": int(len(df)),
        "selected_rows": int(len(selected)),
        "target_rows": args.target,
        "sampling": {
            "method": "stratified random sample, seed 42",
            "caps_per_category": {k: (None if v == 999999 else v)
                                  for k, v in CATEGORY_CAPS.items()},
            "min_content_chars": MIN_CONTENT_CHARS,
            "language_filter": "English only (langdetect, seed 0)",
            "category_used_for": "balancing the sample only, "
                                 "not as a label",
        },
        "sampled_per_category": {k: int(v)
                                 for k, v in sampled_counts.items()},
        "available_per_category_after_filters": {
            k: int(v) for k, v in available.items()
        },
        "missing_author": int(selected["author"].isna().sum()),
        "missing_published_time": int(
            selected["published_time"].isna().sum()),
        "top_sources": {k: int(v) for k, v in
                        selected["domain"].value_counts().head(10).items()},
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_json}.")
    print("Done.")


if __name__ == "__main__":
    main()
