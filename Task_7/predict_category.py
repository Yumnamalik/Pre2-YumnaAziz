"""
Predict the category of a news line from the terminal.

Version: 2026-11-08 v1

Two steps:

  1. Train once and save the model (about 5-10 minutes):
         python predict_category.py --train
     This trains Logistic Regression on all labelled articles in
     Postgres, prints its test accuracy, and saves the trained model
     to category_model.joblib in this folder.

  2. Predict any time after that:
         python predict_category.py
     Type a line, press Enter, and the script prints its category
     and how confident it is. Type exit to quit.

One line can also be predicted directly, without the loop:
    python predict_category.py --predict "Stocks rose after the budget"

Notes:
  - The model is the same Logistic Regression that scored 0.811 on
    the full training run. It is fast to train and fast to load.
  - A longer line gives a better prediction than a very short one,
    because the model was trained on full article titles and text.
  - Data comes from Postgres first (articles_enriched, category
    NOT NULL). With --csv <file> a CSV is used instead.
    The CSV must have title, content and category columns.
"""

import argparse
import os
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "newsdb"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", ""),
}

MODEL_FILE = "category_model.joblib"
CATEGORIES = ["Market/Stock", "Technology", "energy", "health", "politics"]


def load_from_postgres():
    """Read labelled articles from Postgres. Returns a DataFrame or None."""
    try:
        import psycopg2
    except ImportError:
        print("psycopg2 is not installed in this Python, so Postgres cannot be read.")
        return None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute(
            "SELECT title, content, category FROM articles_enriched "
            "WHERE category IS NOT NULL ORDER BY id"
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as exc:  # noqa: BLE001 - show the real reason and stop
        print("Could not read Postgres:", exc)
        return None
    df = pd.DataFrame(rows, columns=["title", "content", "category"])
    print("Postgres: loaded %d labelled rows." % len(df))
    return df


def load_from_csv(path):
    """Read labelled articles from a CSV file."""
    if not os.path.exists(path):
        print("CSV file not found:", path)
        return None
    df = pd.read_csv(path)
    needed = {"title", "content", "category"}
    if not needed.issubset(set(df.columns)):
        print("CSV must have title, content and category columns.")
        return None
    df = df[df["category"].notna()].copy()
    print("CSV: loaded %d labelled rows." % len(df))
    return df


def load_data(csv_path):
    """Load labelled data from Postgres first, or from a CSV if given."""
    if csv_path:
        return load_from_csv(csv_path)
    df = load_from_postgres()
    if df is None or len(df) == 0:
        print("No labelled rows found. Check the database or use --csv.")
        return None
    return df


def make_text(df):
    """Combine title and content into one text per article."""
    title = df["title"].fillna("").astype(str)
    content = df["content"].fillna("").astype(str)
    return (title + " " + content).str.strip()


def train_and_save(csv_path):
    """Train Logistic Regression, report test accuracy, save the model."""
    df = load_data(csv_path)
    if df is None:
        return 2
    print("Rows per category:")
    print(df["category"].value_counts().to_string())

    text = make_text(df)
    labels = df["category"].astype(str)

    vectorizer = TfidfVectorizer(
        max_features=5000,
        ngram_range=(1, 2),
        min_df=2,
        sublinear_tf=True,
        stop_words="english",
    )
    print("Building TF-IDF features (5000 features) ...")
    features = vectorizer.fit_transform(text)
    print("TF-IDF ready: %d features." % features.shape[1])

    # First check the accuracy on a held-out test part.
    x_train, x_test, y_train, y_test = train_test_split(
        features, labels, test_size=0.2, random_state=42, stratify=labels
    )
    model = LogisticRegression(max_iter=1000)
    print("Training Logistic Regression (accuracy check) ...")
    model.fit(x_train, y_train)
    test_accuracy = accuracy_score(y_test, model.predict(x_test))
    print("Test accuracy: %.3f" % test_accuracy)

    # Then train on ALL labelled rows, so the saved model knows the most.
    print("Training the final model on all %d rows ..." % len(df))
    final_model = LogisticRegression(max_iter=1000)
    final_model.fit(features, labels)

    bundle = {"vectorizer": vectorizer, "model": final_model}
    joblib.dump(bundle, MODEL_FILE)
    size_mb = os.path.getsize(MODEL_FILE) / (1024 * 1024)
    print("Model saved to %s (%.1f MB)." % (MODEL_FILE, size_mb))
    print("Now run: python predict_category.py")
    return 0


def load_bundle():
    """Load the saved model. Returns the bundle or None."""
    if not os.path.exists(MODEL_FILE):
        print("No saved model found (%s)." % MODEL_FILE)
        print("Train it first: python predict_category.py --train")
        return None
    try:
        bundle = joblib.load(MODEL_FILE)
    except Exception as exc:  # noqa: BLE001 - show the real reason and stop
        print("Could not load the saved model:", exc)
        return None
    return bundle


def predict_one(bundle, line):
    """Predict the category of one line. Returns (category, confidence)."""
    vectorizer = bundle["vectorizer"]
    model = bundle["model"]
    features = vectorizer.transform([line])
    prediction = model.predict(features)[0]
    probabilities = model.predict_proba(features)[0]
    best_index = int(np.argmax(probabilities))
    confidence = float(probabilities[best_index])
    return prediction, confidence


def predict_loop(bundle):
    """Ask for lines until the user types exit."""
    print("Type a line and press Enter to predict its category.")
    print("Type exit to quit.")
    while True:
        try:
            line = input("Line: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        if line.lower() in ("exit", "quit"):
            print("Goodbye.")
            break
        if not line:
            print("Empty line. Type a line or exit.")
            continue
        category, confidence = predict_one(bundle, line)
        print("Predicted category: %s (confidence %.0f%%)" % (category, confidence * 100))


def main():
    parser = argparse.ArgumentParser(
        description="Predict the category of a news line from the terminal."
    )
    parser.add_argument(
        "--train", action="store_true",
        help="Train the model once and save it to category_model.joblib.",
    )
    parser.add_argument(
        "--predict", metavar="LINE", default=None,
        help="Predict the category of one line and exit.",
    )
    parser.add_argument(
        "--csv", metavar="FILE", default=None,
        help="Read labelled data from this CSV instead of Postgres.",
    )
    args = parser.parse_args()

    if args.train:
        return train_and_save(args.csv)

    bundle = load_bundle()
    if bundle is None:
        return 2

    if args.predict is not None:
        category, confidence = predict_one(bundle, args.predict)
        print("Predicted category: %s (confidence %.0f%%)" % (category, confidence * 100))
        return 0

    predict_loop(bundle)
    return 0


if __name__ == "__main__":
    sys.exit(main())
