# add_manual_labels.py -- v3 (Clustering)
# Fix labels that the verification step found wrong, with manual
# labels from the sample articles. The PRD Step 7 explicitly
# includes manual review, so manual labels are legitimate -- and
# they are marked as manual in the file.
#
# v3 fixes (from the 2026-12-02 verification):
#   cluster 3: "Nagpur Local News" is WRONG -- the 5 samples were
#     mixed (Assam news, a vacuum cleaner, Seoul park, a Belgian
#     car death, a Guardian riddle); only the top words are Nagpur.
#     The cluster is genuinely mixed, so it becomes "Mixed News".
#   cluster 7: "NFL Betting Preview" is TOO NARROW -- the 5 samples
#     were 3 NFL + golf + tennis. The cluster is general sports,
#     so it becomes "Sports News".
#
# What it does:
#   1. Reads Cluster_Data/cluster_labels.json.
#   2. Replaces the label + about of clusters 3 and 7 only.
#   3. Saves the updated JSON. It does NOT touch cluster_data.csv.
# After this, re-run label_cluster.py -- it resumes, finds all 10
# clusters labelled, makes NO API call, and writes the label column
# into cluster_data.csv + the labels section into summary.json.
#
# Usage (from the project root):
#   py -3.14 Clustering\add_manual_labels.py
#   py -3.14 Clustering\label_cluster.py

import json
import os

import pandas as pd

LABELS_PATH = "Cluster_Data/cluster_labels.json"
CLUSTERS_PATH = "Cluster_Data/cluster_data.csv"
SUMMARY_PATH = "Cluster_Data/summary.json"

# Manual label, from the cluster's sample articles (see the
# verification report). The "about" line starts with "Manual label"
# so the file itself shows which labels came from Groq and which
# are manual.
MANUAL = {
    3: ("Mixed News",
        "Manual label -- A mixed cluster: Nagpur and other local "
        "news plus general articles."),
    7: ("Sports News",
        "Manual label -- Sports coverage: NFL, golf, tennis, "
        "games, seasons and results."),
}


def main():
    if not os.path.exists(LABELS_PATH):
        print(f"ERROR: {LABELS_PATH} not found. Run label_cluster.py first.")
        raise SystemExit(1)

    with open(LABELS_PATH, encoding="utf-8") as f:
        labels = json.load(f)

    clusters = pd.read_csv(CLUSTERS_PATH, usecols=["id", "cluster"])

    top_words = {}
    if os.path.exists(SUMMARY_PATH):
        with open(SUMMARY_PATH, encoding="utf-8") as f:
            top_words = json.load(f).get("top_words_per_cluster", {})

    by_cluster = {entry["cluster"]: entry for entry in labels}

    for c in sorted(MANUAL):
        label, about = MANUAL[c]
        sub = clusters[clusters["cluster"] == c]
        if c in by_cluster:
            entry = by_cluster[c]
            old = entry.get("label", "")
            entry["label"] = label
            entry["about"] = about
            print(f"cluster {c}: fixed empty label {old!r} -> {label!r}")
        else:
            entry = {
                "cluster": int(c),
                "label": label,
                "about": about,
                "n_articles": int(len(sub)),
                "sample_ids": [int(i) for i in sub["id"].head(10)],
                "top_words": top_words.get(f"cluster_{c}", []),
            }
            labels.append(entry)
            print(f"cluster {c}: added manual label {label!r} "
                  f"({len(sub)} rows)")

    labels.sort(key=lambda e: e["cluster"])
    with open(LABELS_PATH, "w", encoding="utf-8") as f:
        json.dump(labels, f, indent=2, ensure_ascii=False)

    print(f"\nSaved {LABELS_PATH}: {len(labels)} clusters labelled.")
    print("Now run: py -3.14 Clustering\\label_cluster.py")
    print("(It will resume, make NO API call, and write the labels "
          "into cluster_data.csv + summary.json.)")


if __name__ == "__main__":
    main()
