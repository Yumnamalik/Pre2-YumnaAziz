# split.py -- v2 (Preprocessing)
# PRD: train / validation / test split (+ training-time balancing).
# Input : Processed_Data/processed_data.csv (id, title_clean, summary)
#         Cluster_Data/cluster_data.csv (id, cluster, label -- the
#         label column comes from label_cluster.py, Step 7).
# Output: Train-Test_Data/train.csv, val.csv, test.csv
#         Train-Test_Data/summary.json (counts + label balance)
#
# The FINAL training label is the cluster label (Step 7). The old
# `category` column is NOT used here at all -- it only helped balance
# the 50k sample in Step 1.
#
# SPLIT (trainer's rule): test 20%, and IF validation is done, its
# 10% comes OUT OF the training data -- so train 70% / val 10% /
# test 20%. Stratified by label (every label keeps the same share
# in each split), seed 42.
#
# BALANCING (train split ONLY -- test and validation stay exactly as
# they are, so the evaluation stays honest): minority labels are
# duplicated up to the size of the largest label, the same method
# Yumna already tested in the earlier balancing experiment
# (train_balanced.py), where it lifted energy recall from 0.444 to
# 0.747. Duplication happens AFTER the split, only on training data
# -- the leakage rule from her class notes.
#
# Usage (from the project root):
#   py -3.14 Preprocessing\split.py
#   py -3.14 Preprocessing\split.py --limit 5000   (quick test)

import argparse
import json
import os

import pandas as pd
from sklearn.model_selection import train_test_split

DEFAULT_CSV = "Processed_Data/processed_data.csv"
DEFAULT_CLUSTERS = "Cluster_Data/cluster_data.csv"
DEFAULT_OUT_DIR = "Train-Test_Data"

TRAIN_FRAC = 0.70
VAL_FRAC = 0.10
TEST_FRAC = 0.20


def oversample_train(train):
    """Duplicate minority-label rows in the TRAIN split only, up to
    the largest label's size. Returns (balanced_train, report)."""
    counts = train["label"].value_counts()
    target = int(counts.max())
    parts = []
    report = {}
    for label, n in counts.items():
        sub = train[train["label"] == label]
        if n < target:
            extra = sub.sample(n=target - n, replace=True,
                               random_state=42)
            parts.append(pd.concat([sub, extra], ignore_index=True))
        else:
            parts.append(sub)
        report[str(label)] = {"before": int(n), "after": int(target)}
    balanced = pd.concat(parts, ignore_index=True)
    balanced = balanced.sample(frac=1, random_state=42)
    balanced = balanced.reset_index(drop=True)
    return balanced, report


def main():
    parser = argparse.ArgumentParser(
        description="Train/val/test split + train-only balancing.")
    parser.add_argument("--csv", default=DEFAULT_CSV)
    parser.add_argument("--clusters", default=DEFAULT_CLUSTERS)
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--limit", type=int, default=0,
                        help="Optional row limit for testing.")
    args = parser.parse_args()

    print(f"Loading {args.csv} ...")
    df = pd.read_csv(args.csv, usecols=[
        "id", "title_clean", "summary"])
    print(f"Loading {args.clusters} ...")
    clusters = pd.read_csv(args.clusters, usecols=["id", "label"])
    data = df.merge(clusters, on="id", how="inner")
    n_no_label = len(df) - len(data)
    if n_no_label:
        print(f"Note: {n_no_label} rows have no cluster label and "
              "are left out of the splits.")
    if args.limit:
        data = data.head(args.limit).copy()
    print(f"Rows for splitting: {len(data)}")
    print("Label counts (before split):")
    for label, n in data["label"].value_counts().items():
        print(f"  {label}: {n}")

    # --- Stratified split: test 20% first, then val 10% out of the
    # remaining training data (trainer's rule) -> 70 / 10 / 20 -------
    train_val, test = train_test_split(
        data, test_size=TEST_FRAC, random_state=42,
        stratify=data["label"])
    train, val = train_test_split(
        train_val, test_size=VAL_FRAC / (TRAIN_FRAC + VAL_FRAC),
        random_state=42, stratify=train_val["label"])
    print(f"Split: train {len(train)}, val {len(val)}, "
          f"test {len(test)}.")

    # --- Balance TRAIN only (duplication oversampling) ----------------
    train_bal, balance_report = oversample_train(train)
    print("Train label counts (before -> after balancing):")
    for label, row in balance_report.items():
        print(f"  {label}: {row['before']} -> {row['after']}")
    print(f"Train rows after balancing: {len(train_bal)} "
          f"(val {len(val)}, test {len(test)} unchanged).")

    # --- Save ---------------------------------------------------------
    os.makedirs(args.out_dir, exist_ok=True)
    cols = ["id", "title_clean", "summary", "label"]
    train_path = os.path.join(args.out_dir, "train.csv")
    val_path = os.path.join(args.out_dir, "val.csv")
    test_path = os.path.join(args.out_dir, "test.csv")
    train_bal[cols].to_csv(train_path, index=False)
    val[cols].to_csv(val_path, index=False)
    test[cols].to_csv(test_path, index=False)
    summary = {
        "method": "Stratified 70/10/20 split (seed 42) on the "
                  "cluster label -- test 20%, validation 10% taken "
                  "out of the training data (trainer's rule); "
                  "train-only duplication oversampling to the "
                  "largest label (after the split, train data "
                  "only).",
        "label_source": "Cluster label from Step 7 "
                        "(label_cluster.py). The old category "
                        "column is NOT used.",
        "input_rows": int(len(data)),
        "rows_without_label": int(n_no_label),
        "train_rows_before_balancing": int(len(train)),
        "train_rows_after_balancing": int(len(train_bal)),
        "val_rows": int(len(val)),
        "test_rows": int(len(test)),
        "train_balance": balance_report,
        "val_label_counts": {str(k): int(v) for k, v in
                             val["label"].value_counts().items()},
        "test_label_counts": {str(k): int(v) for k, v in
                              test["label"].value_counts().items()},
        "output_files": [train_path, val_path, test_path],
    }
    out_json = os.path.join(args.out_dir, "summary.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Saved {train_path}, {val_path}, {test_path}, {out_json}.")
    print("Done.")


if __name__ == "__main__":
    main()
