"""
Check which cluster labels the model confuses with each other.

Reads Model_Result/test_predictions.csv (columns: id, true_label,
predicted_label, confidence) and prints:
  1. Overall accuracy (use it to check which model this file came from:
     DistilBERT = 88.04%, BERT = 88.29%)
  2. Per-label recall (how many rows of each true label were correct)
  3. Top 10 confused pairs: true label -> predicted label, with counts
  4. The 3 weakest labels by recall

Saves the same report to Model_Result/confusion_report.txt

Run from the project root (F:\\AI-ML\\news_pipeline_prd):
    py -3.14 check_confusion.py
Or pass a different file:
    py -3.14 check_confusion.py Model_Result\\test_predictions.csv
"""

import sys
from pathlib import Path

import pandas as pd


def find_predictions_file() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    candidates = [
        Path("Model_Result/test_predictions.csv"),
        Path("test_predictions.csv"),
        Path("Model_Result\\test_predictions.csv"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "test_predictions.csv not found. "
        "Copy it into Model_Result/ or pass its path: "
        "py -3.14 check_confusion.py <path to test_predictions.csv>"
    )


def main() -> None:
    pred_path = find_predictions_file()
    print(f"Reading: {pred_path}")
    df = pd.read_csv(pred_path)
    print(f"Columns: {list(df.columns)}")
    print(f"Rows: {len(df)}")

    if "true_label" not in df.columns or "predicted_label" not in df.columns:
        raise ValueError(
            "Expected columns 'true_label' and 'predicted_label'. "
            f"Found columns: {list(df.columns)}"
        )

    # 1. Overall accuracy
    correct = (df["true_label"] == df["predicted_label"]).sum()
    accuracy = correct / len(df) * 100
    print(f"\nOverall accuracy: {accuracy:.2f}% ({correct}/{len(df)} correct)")

    # 2. Per-label recall: for each true label, share predicted correctly
    print("\nPer-label recall (true label -> % predicted correctly):")
    per_label = []
    for label, group in df.groupby("true_label"):
        recall = (group["predicted_label"] == label).mean() * 100
        per_label.append((label, len(group), recall))
        print(f"  {label}: {recall:.1f}% correct ({len(group)} rows)")
    per_label.sort(key=lambda row: row[2])
    print("\nWeakest 3 labels (lowest recall):")
    for label, size, recall in per_label[:3]:
        print(f"  {label}: {recall:.1f}% correct ({size} rows)")

    # 3. Confusion pairs: true -> predicted, only wrong predictions
    wrong = df[df["true_label"] != df["predicted_label"]].copy()
    print(f"\nWrong predictions: {len(wrong)} rows")
    pairs = (
        wrong.groupby(["true_label", "predicted_label"])
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )
    # Share of the true label that went to the wrong label
    true_counts = df.groupby("true_label").size().to_dict()
    pairs["share_of_true_label_pct"] = pairs.apply(
        lambda row: row["count"] / true_counts[row["true_label"]] * 100, axis=1
    )
    print("\nTop 10 confused pairs (true -> predicted):")
    for _, row in pairs.head(10).iterrows():
        print(
            f"  {row['true_label']} -> {row['predicted_label']}: "
            f"{row['count']} rows "
            f"({row['share_of_true_label_pct']:.1f}% of all '{row['true_label']}' rows)"
        )

    # 4. Save report
    out_path = Path("Model_Result/confusion_report.txt")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"Confusion check for: {pred_path}",
        f"Rows: {len(df)}",
        f"Overall accuracy: {accuracy:.2f}% ({correct}/{len(df)} correct)",
        "",
        "Per-label recall (true label -> % predicted correctly):",
    ]
    for label, size, recall in sorted(per_label, key=lambda row: row[2]):
        lines.append(f"  {label}: {recall:.1f}% correct ({size} rows)")
    lines.append("")
    lines.append("Top 10 confused pairs (true -> predicted):")
    for _, row in pairs.head(10).iterrows():
        lines.append(
            f"  {row['true_label']} -> {row['predicted_label']}: "
            f"{row['count']} rows "
            f"({row['share_of_true_label_pct']:.1f}% of all '{row['true_label']}' rows)"
        )
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport saved to: {out_path}")
    print("Done. Send the Top 10 pairs back to decide: drop, split, or merge.")


if __name__ == "__main__":
    main()
