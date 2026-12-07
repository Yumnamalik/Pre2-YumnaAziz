# preview_summaries.py -- v3
# Makes a readable CSV of the summaries done so far (from summary_progress.json).
# No pandas needed -- uses only the Python standard library, so the
# Application Control DLL block on pandas cannot stop it.
# v3: raises the csv field size limit -- some article contents are longer
# than the default 128KB limit and would crash the reader.
# Run from the project root:  py -3.14 preview_summaries.py
# Output: summaries_preview_18k.csv (id, title, summary) -- open it in Excel.

import csv
import json

csv.field_size_limit(10_000_000)

CKPT = r"F:\AI-ML\news_pipeline_prd\summary_progress.json"
CSV_IN = r"F:\AI-ML\news_pipeline_prd\Clean_Data\clean_data.csv"
CSV_OUT = r"F:\AI-ML\news_pipeline_prd\summaries_preview_18k.csv"

with open(CKPT, encoding="utf-8") as f:
    ckpt = json.load(f)

print("Summaries in checkpoint:", len(ckpt))

rows = 0
with open(CSV_IN, encoding="utf-8", newline="") as fin, open(
    CSV_OUT, "w", encoding="utf-8-sig", newline=""
) as fout:
    reader = csv.DictReader(fin)
    writer = csv.DictWriter(fout, fieldnames=["id", "title", "summary"])
    writer.writeheader()
    for row in reader:
        rid = str(row["id"])
        if rid in ckpt:
            writer.writerow({"id": rid, "title": row["title"], "summary": ckpt[rid]})
            rows += 1

print("Saved:", CSV_OUT, "rows:", rows)
