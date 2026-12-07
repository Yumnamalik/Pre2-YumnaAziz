"""
Show real example titles for the top confused label pairs.

Reads:
  Model_Result/test_predictions.csv
    (columns: id, true_label, predicted_label, confidence)
  Train-Test_Data/test.csv
    (columns: id, title_clean, summary, label)

For each of the top 10 confused pairs (true -> predicted), prints
5 example rows: title, a short part of the summary, and the model
confidence. Use the titles to judge: is the article truly ambiguous,
or is the true label wrong?

Saves the same output to Model_Result/confusion_examples.txt

Run from the project root (F:\\AI-ML\\news_pipeline_prd):
    py -3.14 check_examples.py
"""

import sys
from pathlib import Path

import pandas as pd


def find_file(candidates, description):
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return path
    raise FileNotFoundError(
        f"{description} not found. Tried: {', '.join(str(c) for c in candidates)}"
    )


def short_text(value, limit=180):
    text = "" if pd.isna(value) else str(value).strip().replace("\n", " ")
    if len(text) > limit:
        return text[:limit] + "..."
    return text


def main():
    pred_path = find_file(
        [
            "Model_Result/test_predictions.csv",
            "test_predictions.csv",
            "Model_Result\\test_predictions.csv",
        ],
        "test_predictions.csv",
    )
    test_path = find_file(
        [
            "Train-Test_Data/test.csv",
            "test.csv",
            "Train-Test_Data\\test.csv",
        ],
        "test.csv",
    )
    print(f"Reading predictions: {pred_path}")
    print(f"Reading test data: {test_path}")

    pred_df = pd.read_csv(pred_path)
    test_df = pd.read_csv(test_path)

    title_col = "title_clean" if "title_clean" in test_df.columns else "title"
    summary_col = "summary" if "summary" in test_df.columns else None
    print(f"Title column used: {title_col}")

    merged = pred_df.merge(
        test_df[["id", title_col] + ([summary_col] if summary_col else [])],
        on="id",
        how="left",
    )
    print(f"Rows after joining on id: {len(merged)}")

    wrong = merged[merged["true_label"] != merged["predicted_label"]].copy()
    pairs = (
        wrong.groupby(["true_label", "predicted_label"])
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
        .head(10)
    )

    lines = []
    lines.append(f"Top confused pairs from: {pred_path}")
    lines.append(f"Test rows: {len(merged)}, wrong: {len(wrong)}")
    lines.append("")

    for _, pair in pairs.iterrows():
        true_label = pair["true_label"]
        pred_label = pair["predicted_label"]
        count = pair["count"]
        header = (
            f"=== {true_label} -> {pred_label} "
            f"({count} rows) ==="
        )
        print(f"\n{header}")
        lines.append(header)
        examples = wrong[
            (wrong["true_label"] == true_label)
            & (wrong["predicted_label"] == pred_label)
        ].head(5)
        for i, (_, row) in enumerate(examples.iterrows(), start=1):
            title = short_text(row.get(title_col, ""), limit=160)
            summary = (
                short_text(row.get(summary_col, ""), limit=180)
                if summary_col
                else ""
            )
            confidence = row.get("confidence", "")
            try:
                confidence_text = f"{float(confidence):.2f}"
            except (TypeError, ValueError):
                confidence_text = str(confidence)
            print(f"\n  {i}. {title}")
            if summary:
                print(f"     Summary: {summary}")
            print(f"     Confidence: {confidence_text} | id: {row['id']}")
            lines.append("")
            lines.append(f"  {i}. {title}")
            if summary:
                lines.append(f"     Summary: {summary}")
            lines.append(
                f"     Confidence: {confidence_text} | id: {row['id']}"
            )
        lines.append("")

    out_path = Path("Model_Result/confusion_examples.txt")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nExamples saved to: {out_path}")
    print("Done. Read the titles and judge each pair:")
    print("  - If titles clearly belong to the TRUE label, the model is wrong.")
    print("  - If titles could belong to EITHER label, the labels overlap.")
    print("  - If titles belong to NEITHER label, the cluster label is wrong.")


if __name__ == "__main__":
    main()
