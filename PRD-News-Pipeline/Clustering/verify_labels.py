# verify_labels.py -- v1 (Clustering)
# Verify the Step 7 cluster labels BEFORE training (PRD Step 7
# manual review). For every cluster it prints: the label, size,
# top words, 5 sample articles (title + summary), and the mean
# silhouette score (5,000-row sample, seed 42) -- the weakest
# clusters need the closest look. The same report is saved to
# Cluster_Data/label_verification.txt for the final report.
#
# How to use the report: read the 5 samples of each cluster and
# ask "does the label describe what these articles are actually
# about?" If a label is wrong, fix it in
# Cluster_Data/cluster_labels.json, re-run label_cluster.py (it
# resumes and finalises the CSV), then re-run split.py.
#
# Usage (from the project root):
#   py -3.14 Clustering\verify_labels.py

import json
import os

import numpy as np
import pandas as pd
from sklearn.metrics import silhouette_samples

CLUSTERS_PATH = "Cluster_Data/cluster_data.csv"
CSV_PATH = "Processed_Data/processed_data.csv"
LABELS_PATH = "Cluster_Data/cluster_labels.json"
SUMMARY_PATH = "Cluster_Data/summary.json"
FEATURES_PATH = "Processed_Data/features.npz"
REPORT_PATH = "Cluster_Data/label_verification.txt"

SAMPLES_PER_CLUSTER = 5
SILHOUETTE_SAMPLE = 5000


def short(text, n=150):
    """One line, at most n characters."""
    text = " ".join(str(text).split())
    return text[:n] + ("..." if len(text) > n else "")


def main():
    lines = []
    out = lambda s="": (print(s), lines.append(s))

    clusters = pd.read_csv(CLUSTERS_PATH)
    df = pd.read_csv(CSV_PATH, usecols=["id", "title", "summary"])
    with open(LABELS_PATH, encoding="utf-8") as f:
        labels = {e["cluster"]: e for e in json.load(f)}
    top_words = {}
    if os.path.exists(SUMMARY_PATH):
        with open(SUMMARY_PATH, encoding="utf-8") as f:
            top_words = json.load(f).get("top_words_per_cluster", {})

    # Align rows with features.npz (same order as processed_data.csv).
    df["_row"] = np.arange(len(df))
    merged = clusters.merge(df, on="id", how="left").sort_values("_row")
    merged = merged.reset_index(drop=True)

    out("LABEL VERIFICATION -- read the samples, judge each label")
    out(f"Rows: {len(merged)}, clusters: {merged['cluster'].nunique()}")
    out("")

    for c in sorted(merged["cluster"].unique()):
        sub = merged[merged["cluster"] == c]
        label = labels.get(int(c), {}).get("label", "(no label)")
        words = top_words.get(f"cluster_{c}", [])
        pct = 100.0 * len(sub) / len(merged)
        out(f"Cluster {c} ({len(sub)} rows, {pct:.1f}%): {label}")
        out(f"  Top words: {', '.join(words[:10])}")
        sample = sub.sample(n=min(SAMPLES_PER_CLUSTER, len(sub)),
                            random_state=42)
        for i, (_, row) in enumerate(sample.iterrows(), 1):
            out(f"  {i}. {short(row['title'], 100)}")
            out(f"     {short(row['summary'], 150)}")
        out("")

    # Mean silhouette per cluster (5,000-row sample, seed 42).
    # features.npz may store the array under any key name, so pick
    # the array whose row count matches the cluster file.
    data = np.load(FEATURES_PATH)
    feats = None
    for key in data.files:
        arr = data[key]
        if arr.ndim == 2 and len(arr) == len(merged):
            feats = arr
            break
    if feats is None:
        out("Skipped silhouette: no array in features.npz matches "
            "the cluster_data.csv row count.")
        out("")
    else:
        rng = np.random.RandomState(42)
        idx = rng.choice(len(merged), size=min(SILHOUETTE_SAMPLE,
                                               len(merged)),
                         replace=False)
        sil = silhouette_samples(feats[idx],
                                 merged["cluster"].values[idx])
        sil_df = pd.DataFrame({"cluster": merged["cluster"].values[idx],
                               "silhouette": sil})
        means = sil_df.groupby("cluster")["silhouette"].mean()
        out("Mean silhouette per cluster (5,000-row sample):")
        out("  Higher = tighter, better separated. Lowest = check first.")
        for c in sorted(means.index):
            flag = "  <-- LOWEST, check carefully" \
                if means[c] == means.min() else ""
            out(f"  Cluster {c}: {means[c]:.4f}{flag}")
        out("")

    out("CHECKLIST -- for each cluster, ask:")
    out("  1. Do the 5 sample articles match the label?")
    out("  2. Do the top words match the label?")
    out("  3. Is the label too narrow or too broad?")
    out("If a label is wrong: fix it in cluster_labels.json, run")
    out("  py -3.14 Clustering\\label_cluster.py")
    out("then re-run split.py before training.")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"\nSaved {REPORT_PATH}.")


if __name__ == "__main__":
    main()
