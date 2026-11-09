"""lazypredict on the news category task (one of six AutoML libraries).

Version: 2026-11-08 v2

What this script does:
    1. Loads the labelled articles (same data as train_models.py):
       Postgres table articles_enriched first, news_data.csv as the
       fallback. Only rows with a known category are used.
    2. Splits the data 80/20 with seed 42 (exactly like
       train_models.py), so the accuracy can be compared fairly
       with the other five AutoML scripts and with the earlier
       result (best 0.811, MLP / Logistic Regression).
    3. Turns title + content into TF-IDF features (default 500
       features, fitted on the training rows only).
    4. Runs LazyClassifier, which trains about 30 ready-made
       scikit-learn models. The script then sorts the result
       table by Accuracy itself and takes the top one, because
       lazypredict 0.4.0 sorts its table by Balanced Accuracy,
       not by Accuracy. The best one of those is the
       lazypredict result.
    5. Saves the result to automl_results_lazypredict.json, so
       plot_automl_results.py can draw the comparison chart.

Install:
    pip install lazypredict
    (The newest release, 0.4.0, allows Python 3.10 and newer.
    Older releases only supported up to Python 3.13, so if the
    install fails on Python 3.14, use a Python 3.12 environment.)
    Optional, for the full model list including XGBoost,
    LightGBM and CatBoost (they are strong models for this
    task, but the install is much bigger):
        pip install "lazypredict[boost]"

Usage, from the project folder:
    python automl_lazypredict.py --limit 5000
    python automl_lazypredict.py --limit 5000 --max-features 500
    python automl_lazypredict.py --csv news_data.csv --limit 5000

Optional arguments:
    --limit N        train on only the first N labelled rows.
    --max-features N number of TF-IDF features (default 500).
    --csv FILE       read the data from this CSV file instead of
                     Postgres (the file needs title, content and
                     category columns).

Note: lazypredict does no tuning of its own. It only runs the
ready-made models with their default settings and shows which
one is best. That is exactly what it is for: a quick first
check, not a final tuned model.

The script never writes to the database.
"""

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "newsdb"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", ""),
}

RANDOM_STATE = 42
TEST_SIZE = 0.2
LIBRARY_NAME = "lazypredict"
RESULT_FILE = "automl_results_lazypredict.json"


def load_from_postgres(limit):
    """Read labelled rows from articles_enriched. Returns a DataFrame
    or None when Postgres is not reachable from this terminal."""
    if not DB_CONFIG["password"]:
        print("Postgres: PGPASSWORD is not set in this terminal window.")
        return None
    try:
        import psycopg2
    except ImportError:
        print("Postgres: psycopg2 is not installed in this Python.")
        return None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
    except Exception as exc:
        print("Postgres: NOT available (%s)." % exc)
        return None
    query = (
        "SELECT id, title, content, category FROM articles_enriched "
        "WHERE category IS NOT NULL ORDER BY id ASC"
    )
    if limit is not None:
        query += " LIMIT %s"
    try:
        with conn.cursor() as cur:
            if limit is not None:
                cur.execute(query, (limit,))
            else:
                cur.execute(query)
            rows = cur.fetchall()
        df = pd.DataFrame(
            rows, columns=["id", "title", "content", "category"])
    except Exception as exc:
        print("Postgres: the query failed (%s)." % exc)
        return None
    finally:
        conn.close()
    print("Postgres: loaded %d labelled rows." % len(df))
    return df


def load_from_csv(path, limit):
    """Read labelled rows from a CSV file. Returns a DataFrame."""
    if not os.path.exists(path):
        print("CSV: file '%s' was not found in this folder." % path)
        return None
    try:
        df = pd.read_csv(path, usecols=lambda c: c in (
            "id", "title", "content", "article_text", "category"))
    except Exception as exc:
        print("CSV: could not be read (%s)." % exc)
        return None
    if "article_text" in df.columns and "content" not in df.columns:
        df = df.rename(columns={"article_text": "content"})
    for needed in ("title", "content", "category"):
        if needed not in df.columns:
            print("CSV: column '%s' is missing from '%s'." % (needed, path))
            return None
    df = df[df["category"].notna()].copy()
    if limit is not None:
        df = df.head(limit)
    print("CSV: loaded %d labelled rows from '%s'." % (len(df), path))
    return df


def load_data(args):
    """Postgres first, CSV as the fallback. Exits with a clear
    message when neither source works."""
    if args.csv:
        return load_from_csv(args.csv, args.limit)
    df = load_from_postgres(args.limit)
    if df is not None:
        return df
    print("Trying the CSV file 'news_data.csv' instead.")
    return load_from_csv("news_data.csv", args.limit)


def main():
    parser = argparse.ArgumentParser(
        description="lazypredict on the news category task.")
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Train on only the first N labelled rows (quick test).",
    )
    parser.add_argument(
        "--max-features", type=int, default=500,
        help="Number of TF-IDF features (default 500).",
    )
    parser.add_argument(
        "--csv", default=None,
        help="Read data from this CSV file instead of Postgres.",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit <= 0:
        print("Error: --limit must be a positive number.")
        return 1
    if args.max_features <= 0:
        print("Error: --max-features must be a positive number.")
        return 1

    try:
        from lazypredict.Supervised import LazyClassifier
    except ImportError:
        print("lazypredict is NOT installed in this Python.")
        print("Install it first:")
        print("    pip install lazypredict")
        return 2

    df = load_data(args)
    if df is None or len(df) == 0:
        print("Error: no labelled rows could be loaded.")
        print("Set PGPASSWORD and run again, or put news_data.csv "
              "in this folder.")
        return 1

    df["title"] = df["title"].fillna("").astype(str)
    df["content"] = df["content"].fillna("").astype(str)
    df["category"] = df["category"].astype(str)
    df = df[(df["title"].str.strip() != "") |
            (df["content"].str.strip() != "")]
    if len(df) == 0:
        print("Error: every labelled row has an empty title and content.")
        return 1

    print()
    print("Labelled rows used: %d" % len(df))
    print("Rows per category:")
    for label, count in df["category"].value_counts().items():
        print("  %s: %d" % (label, count))

    texts = (df["title"] + " " + df["content"]).tolist()
    labels = df["category"].tolist()

    x_train_text, x_test_text, y_train, y_test = train_test_split(
        texts, labels, test_size=TEST_SIZE, random_state=RANDOM_STATE,
        stratify=labels)
    print("Training rows: %d, test rows: %d."
          % (len(y_train), len(y_test)))

    majority = pd.Series(y_train).value_counts().idxmax()
    baseline = accuracy_score(y_test, [majority] * len(y_test))
    print("Baseline (always guess '%s'): accuracy %.3f"
          % (majority, baseline))

    print()
    print("Building TF-IDF features (%d features) ..." % args.max_features)
    t0 = time.perf_counter()
    vectorizer = TfidfVectorizer(
        max_features=args.max_features, ngram_range=(1, 2), min_df=2,
        sublinear_tf=True, stop_words="english")
    x_train_tfidf = vectorizer.fit_transform(x_train_text)
    x_test_tfidf = vectorizer.transform(x_test_text)
    print("TF-IDF ready: %d features, %.1f seconds."
          % (x_train_tfidf.shape[1], time.perf_counter() - t0))

    # lazypredict needs plain dense tables, so the sparse TF-IDF
    # matrix is turned into a normal table first. Every one of the
    # six scripts does this same step, so the features are equal.
    feature_names = ["tfidf_%d" % i
                     for i in range(x_train_tfidf.shape[1])]
    x_train = pd.DataFrame(x_train_tfidf.toarray(),
                           columns=feature_names)
    x_test = pd.DataFrame(x_test_tfidf.toarray(),
                          columns=feature_names)

    print()
    print("Running LazyClassifier (about 30 models, no tuning) ...")
    t0 = time.perf_counter()
    clf = LazyClassifier(verbose=0, ignore_warnings=True,
                         custom_metric=None)
    # Labels are passed as pandas Series, which is what
    # LazyClassifier expects.
    models, _predictions = clf.fit(
        x_train, x_test, pd.Series(y_train), pd.Series(y_test))
    seconds = time.perf_counter() - t0

    # lazypredict 0.4.0 sorts its table by Balanced Accuracy,
    # not by Accuracy. Sort it by Accuracy here, best first,
    # so the "best" model is the one with the highest accuracy.
    # Without this, the saved accuracy would be wrong: the top
    # row by Balanced Accuracy was NearestCentroid (0.649),
    # while LinearDiscriminantAnalysis had accuracy 0.790.
    models = models.sort_values("Accuracy", ascending=False)

    # The table is now sorted by accuracy, best first.
    best_model = str(models.index[0])
    acc = float(models.iloc[0]["Accuracy"])
    print()
    print("lazypredict best model: %s" % best_model)
    print("lazypredict: accuracy %.3f (%.1f seconds)" % (acc, seconds))
    print()
    print("Top 5 models:")
    print(models[["Accuracy", "Balanced Accuracy", "F1 Score",
                  "Time Taken"]].head(5).to_string())

    result = {
        "library": LIBRARY_NAME,
        "accuracy": round(float(acc), 4),
        "rows": len(df),
        "train_rows": len(y_train),
        "test_rows": len(y_test),
        "features": int(x_train.shape[1]),
        "seconds": round(float(seconds), 1),
        "best_model": best_model,
    }
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print()
    print("Result saved to %s." % RESULT_FILE)
    print("Summary: %s accuracy %.3f on %d test rows, %d rows total, "
          "%.1f seconds." % (LIBRARY_NAME, acc, len(y_test), len(df),
                             seconds))
    return 0


if __name__ == "__main__":
    sys.exit(main())
