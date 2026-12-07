# features.py -- v1 (Preprocessing)
# PRD Step 5: Feature Engineering.
# Input : Processed_Data/processed_data.csv (title_clean, content_clean,
#         summary -- written by summarizer.py, Step 3)
# Output: Processed_Data/features.npz (reduced feature matrix + ids)
#         Processed_Data/features_summary.json (shapes, variance, params)
#
# METHOD (same tools Yumna already knows from the earlier tasks):
#   1. Text = title + summary (PRD Step 5: title and summary are the
#      inputs). Rows with an empty summary fall back to the first 600
#      characters of the cleaned content, so no row is dropped.
#   2. TF-IDF vectorization: max 500 features, word pairs (1,2),
#      min_df 2, sublinear TF, English stop words removed.
#      (500 features, the same size used in the AutoML and PCA tasks,
#      so the dense matrix fits in memory: 50,000 x 500.)
#   3. Dimensionality reduction: plain sklearn PCA (no TruncatedSVD),
#      fitted on 100 components; the first 50 components are saved as
#      the feature matrix for clustering (Step 6). The summary JSON
#      reports how much variance those 50 components keep.
#
# The text table itself is NOT changed: processed_data.csv stays as
# the summarizer wrote it; the features live in features.npz next
# to it. Clustering (Step 6) reads features.npz.
#
# Usage (from the project root, in env_pycaret):
#   python Preprocessing\features.py [--limit 5000]

import argparse
import json
import os

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import TfidfVectorizer

DEFAULT_IN = "Processed_Data/processed_data.csv"
DEFAULT_NPZ = "Processed_Data/features.npz"
DEFAULT_JSON = "Processed_Data/features_summary.json"

MAX_FEATURES = 500
N_COMPONENTS_FIT = 100
N_COMPONENTS_KEEP = 50


def build_text(row):
    """Title + summary; fall back to content start if summary is empty."""
    title = str(row["title_clean"]) if pd.notna(row["title_clean"]) \
        else ""
    summary = str(row["summary"]) if pd.notna(row["summary"]) else ""
    if not summary.strip():
        content = str(row["content_clean"]) \
            if pd.notna(row["content_clean"]) else ""
        summary = content[:600]
    return (title + " " + summary).strip()


def main():
    parser = argparse.ArgumentParser(
        description="Feature engineering: TF-IDF + PCA on title+summary."
    )
    parser.add_argument("--input", default=DEFAULT_IN,
                        help="Input CSV (default Processed_Data/"
                        "processed_data.csv).")
    parser.add_argument("--limit", type=int, default=0,
                        help="Optional row limit for testing.")
    args = parser.parse_args()

    print(f"Loading {args.input} ...")
    df = pd.read_csv(args.input)
    if args.limit:
        df = df.head(args.limit).copy()
    print(f"Loaded {len(df)} rows.")

    df["text"] = df.apply(build_text, axis=1)
    empty = int((df["text"].str.strip() == "").sum())
    print(f"Rows with empty text: {empty} (kept; TF-IDF gives them zeros).")

    print(f"TF-IDF (max_features={MAX_FEATURES}, ngram 1-2) ...")
    vectorizer = TfidfVectorizer(max_features=MAX_FEATURES,
                                 ngram_range=(1, 2), min_df=2,
                                 sublinear_tf=True,
                                 stop_words="english")
    X = vectorizer.fit_transform(df["text"])
    print(f"TF-IDF matrix: {X.shape[0]} rows x {X.shape[1]} features.")
    X_dense = X.toarray()
    print(f"Dense matrix in memory: "
          f"{X_dense.nbytes / 1024 / 1024:.0f} MB.")

    print(f"PCA (fit {N_COMPONENTS_FIT} components, "
          f"keep {N_COMPONENTS_KEEP}) ...")
    pca = PCA(n_components=N_COMPONENTS_FIT, random_state=42)
    X_pca = pca.fit_transform(X_dense)
    cum_var = np.cumsum(pca.explained_variance_ratio_)
    for k in (10, 25, 50, 100):
        print(f"  variance kept by {k} dims: {cum_var[k - 1]:.3f}")
    X_reduced = X_pca[:, :N_COMPONENTS_KEEP].astype(np.float32)
    kept_var = float(cum_var[N_COMPONENTS_KEEP - 1])
    print(f"Saved {N_COMPONENTS_KEEP} dims, variance kept: {kept_var:.3f}")

    ids = df["id"].values if "id" in df.columns \
        else np.arange(len(df))
    os.makedirs(os.path.dirname(DEFAULT_NPZ), exist_ok=True)
    np.savez_compressed(DEFAULT_NPZ, X=X_reduced, ids=ids)
    print(f"Saved {DEFAULT_NPZ}: {X_reduced.shape}.")

    summary = {
        "method": "TF-IDF (title + summary) then plain sklearn PCA",
        "input_rows": int(len(df)),
        "tfidf_features": int(X.shape[1]),
        "tfidf_params": {
            "max_features": MAX_FEATURES,
            "ngram_range": [1, 2],
            "min_df": 2,
            "sublinear_tf": True,
            "stop_words": "english",
        },
        "pca_fitted_components": N_COMPONENTS_FIT,
        "pca_kept_components": N_COMPONENTS_KEEP,
        "variance_kept": {
            "10_dims": round(float(cum_var[9]), 3),
            "25_dims": round(float(cum_var[24]), 3),
            "50_dims": round(float(cum_var[49]), 3),
            "100_dims": round(float(cum_var[99]), 3),
        },
        "feature_matrix_shape": [int(X_reduced.shape[0]),
                                 int(X_reduced.shape[1])],
        "rows_with_empty_text": empty,
        "output_files": [DEFAULT_NPZ, DEFAULT_JSON],
    }
    with open(DEFAULT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Saved {DEFAULT_JSON}.")
    print("Done.")


if __name__ == "__main__":
    main()
