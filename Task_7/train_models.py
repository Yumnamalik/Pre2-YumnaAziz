"""Train machine learning models on the scraped news data and check accuracy.

Version: 2026-11-07 v1

Task: the trainer taught linear regression, logistic regression,
activation function, decision tree, random forest, KNN and SVM.
This script trains a model for each of them on the news articles
and reports the accuracy, so the results can be shown to the trainer.

What the script does, in order:
    1. Loads the labelled articles: only rows whose category is
       already known (48,298 rows). Rows with a NULL category have
       no label, so they cannot be used for training.
    2. Splits the data into a training set (80%) and a test set
       (20%). The model never sees the test answers while training.
    3. Turns title + content into TF-IDF features (the beginner
       feature engineering step, applied here inside the script).
    4. Trains one model per algorithm and prints the accuracy of
       each model on the test set, plus a simple baseline (always
       guessing the most common category) for comparison.
    5. Trains linear regression separately on a number (content
       length in words, predicted from title length). Accuracy does
       not apply to numbers, so it reports R-squared instead.
    6. Shows the activation function idea with a small demo
       (sigmoid and ReLU values) and trains a small neural network
       (MLPClassifier, activation = relu) on the same features.
    7. Saves the same summary to model_results.txt.

Where the data comes from (in this order):
    - Postgres table articles_enriched, when PGPASSWORD is set in
      this terminal window (same setup as the other scripts).
    - Otherwise the CSV file news_data.csv in this folder
      (use --csv to give a different file name).

Usage, from the project folder:
    python train_models.py --limit 5000     (quick test, about 2-3 min)
    python train_models.py                  (full run, about 10-20 min)

Optional arguments:
    --limit N      train on only the first N labelled rows.
    --csv FILE     read the data from this CSV file instead of
                   Postgres (the file needs title, content or
                   article_text, and category columns).

The full run needs the labelled rows only; it never touches the
raw articles table and never writes to the database.
"""

import argparse
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (accuracy_score, classification_report,
                             mean_absolute_error, r2_score)
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier

# A small neural network uses few passes on purpose (max_iter = 50),
# so its "did not converge" warning is expected, not an error.
warnings.filterwarnings("ignore", category=ConvergenceWarning)

DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "newsdb"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", ""),
}

RANDOM_STATE = 42
TEST_SIZE = 0.2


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
        if limit is not None:
            df = pd.read_sql(query, conn, params=(limit,))
        else:
            df = pd.read_sql(query, conn)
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
        df = load_from_csv(args.csv, args.limit)
        if df is None:
            return None
        return df
    df = load_from_postgres(args.limit)
    if df is not None:
        return df
    print("Trying the CSV file 'news_data.csv' instead.")
    return load_from_csv("news_data.csv", args.limit)


def activation_demo():
    """Small demo: what sigmoid and ReLU do to the same inputs."""
    print()
    print("Activation function demo (sigmoid vs ReLU):")
    print("  input   sigmoid   ReLU")
    for x in (-3.0, -1.0, 0.0, 1.0, 3.0):
        sigmoid = 1.0 / (1.0 + np.exp(-x))
        relu = max(0.0, x)
        print("  %5.1f   %7.3f   %4.1f" % (x, sigmoid, relu))
    print("  Sigmoid squeezes any number into 0..1 (the same curve")
    print("  logistic regression uses). ReLU keeps positives as")
    print("  they are and turns negatives into 0.")


def main():
    parser = argparse.ArgumentParser(
        description="Train ML models on the news data and report accuracy."
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Train on only the first N labelled rows (quick test).",
    )
    parser.add_argument(
        "--csv", default=None,
        help="Read data from this CSV file instead of Postgres.",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit <= 0:
        print("Error: --limit must be a positive number.")
        return 1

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
    title_words = df["title"].str.split().str.len().fillna(0).to_numpy()
    title_chars = df["title"].str.len().fillna(0).to_numpy()
    content_words = df["content"].str.split().str.len().fillna(0).to_numpy()
    numbers = np.column_stack([title_words, title_chars])

    (x_train_text, x_test_text, y_train, y_test,
     num_train, num_test, y_num_train, y_num_test) = train_test_split(
        texts, labels, numbers, content_words,
        test_size=TEST_SIZE, random_state=RANDOM_STATE, stratify=labels)
    print("Training rows: %d, test rows: %d."
          % (len(y_train), len(y_test)))

    # Baseline: always guessing the most common category. A real
    # model must beat this number, or it has learned nothing.
    majority = pd.Series(y_train).value_counts().idxmax()
    baseline = accuracy_score(y_test, [majority] * len(y_test))
    print("Baseline (always guess '%s'): accuracy %.3f"
          % (majority, baseline))

    print()
    print("Building TF-IDF features from title + content ...")
    t0 = time.perf_counter()
    vectorizer = TfidfVectorizer(
        max_features=5000, ngram_range=(1, 2), min_df=2,
        sublinear_tf=True, stop_words="english")
    x_train_tfidf = vectorizer.fit_transform(x_train_text)
    x_test_tfidf = vectorizer.transform(x_test_text)
    print("TF-IDF ready: %d features, %.1f seconds."
          % (x_train_tfidf.shape[1], time.perf_counter() - t0))

    results = {}
    predictions = {}
    timings = {}

    def run_classifier(name, model, x_train, x_test):
        print("Training %s ..." % name)
        t0 = time.perf_counter()
        model.fit(x_train, y_train)
        pred = model.predict(x_test)
        acc = accuracy_score(y_test, pred)
        results[name] = acc
        predictions[name] = pred
        timings[name] = time.perf_counter() - t0
        print("  %s: accuracy %.3f (%.1f seconds)"
              % (name, acc, timings[name]))

    print()
    run_classifier("Logistic Regression",
                   LogisticRegression(max_iter=1000,
                                      random_state=RANDOM_STATE),
                   x_train_tfidf, x_test_tfidf)
    run_classifier("Decision Tree",
                   DecisionTreeClassifier(max_depth=30, min_samples_leaf=5,
                                          random_state=RANDOM_STATE),
                   x_train_tfidf, x_test_tfidf)
    run_classifier("SVM (LinearSVC)",
                   LinearSVC(C=1.0, max_iter=2000,
                             random_state=RANDOM_STATE),
                   x_train_tfidf, x_test_tfidf)
    run_classifier("KNN (k=5, cosine)",
                   KNeighborsClassifier(n_neighbors=5, metric="cosine",
                                        algorithm="brute", n_jobs=-1),
                   x_train_tfidf, x_test_tfidf)

    # Random forest and the small neural network need dense numbers,
    # and TF-IDF is sparse, so both use the same 100-component
    # reduction (TruncatedSVD) of the TF-IDF features.
    print()
    print("Reducing TF-IDF to 100 dense components (TruncatedSVD) "
          "for Random Forest and the neural network ...")
    t0 = time.perf_counter()
    svd = TruncatedSVD(n_components=100, random_state=RANDOM_STATE)
    x_train_dense = svd.fit_transform(x_train_tfidf)
    x_test_dense = svd.transform(x_test_tfidf)
    print("SVD ready: %.1f seconds." % (time.perf_counter() - t0))

    run_classifier("Random Forest",
                   RandomForestClassifier(n_estimators=100, n_jobs=-1,
                                          random_state=RANDOM_STATE),
                   x_train_dense, x_test_dense)
    run_classifier("Neural Network (MLP, relu)",
                   MLPClassifier(hidden_layer_sizes=(100,),
                                 activation="relu", max_iter=50,
                                 random_state=RANDOM_STATE),
                   x_train_dense, x_test_dense)

    # Linear regression predicts a NUMBER, so accuracy does not
    # apply to it. It predicts content length (words) from title
    # length, and reports R-squared instead.
    print()
    print("Linear Regression (predicting content length in words "
          "from title length):")
    t0 = time.perf_counter()
    lin_reg = LinearRegression()
    lin_reg.fit(num_train, y_num_train)
    num_pred = lin_reg.predict(num_test)
    r2 = r2_score(y_num_test, num_pred)
    mae = mean_absolute_error(y_num_test, num_pred)
    print("  R-squared: %.3f, mean absolute error: %.1f words "
          "(%.1f seconds)" % (r2, mae, time.perf_counter() - t0))
    print("  Accuracy is not reported here: accuracy counts right")
    print("  categories, and this model predicts a number.")

    activation_demo()

    best_name = max(results, key=results.get)
    print()
    print("Summary (test accuracy, best first):")
    for name in sorted(results, key=results.get, reverse=True):
        print("  %-28s %.3f" % (name, results[name]))
    print("  Baseline (always '%s')    %.3f" % (majority, baseline))
    print("Best model: %s (accuracy %.3f)."
          % (best_name, results[best_name]))
    print()
    print("Classification report for the best model (%s):" % best_name)
    print(classification_report(y_test, predictions[best_name], digits=3))

    lines = []
    lines.append("Model training results (news data, category prediction)")
    lines.append("Labelled rows used: %d" % len(df))
    lines.append("Training rows: %d, test rows: %d"
                 % (len(y_train), len(y_test)))
    lines.append("Baseline (always guess '%s'): accuracy %.3f"
                 % (majority, baseline))
    lines.append("")
    lines.append("Test accuracy, best first:")
    for name in sorted(results, key=results.get, reverse=True):
        lines.append("  %s: %.3f (%.1f seconds)"
                     % (name, results[name], timings[name]))
    lines.append("Best model: %s (accuracy %.3f)."
                 % (best_name, results[best_name]))
    lines.append("")
    lines.append("Linear Regression (content length in words): "
                 "R-squared %.3f, mean absolute error %.1f words."
                 % (r2, mae))
    with open("model_results.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("Summary saved to model_results.txt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
