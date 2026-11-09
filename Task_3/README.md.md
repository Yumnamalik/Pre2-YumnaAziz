# Task 3 — Preprocessing: Cleaning the Scraped News Articles

**Status: COMPLETED 27 October 2026 — 100,087 clean rows, 913 rejected rows, out of 101,000 raw rows.**

## The task

Clean the scraped news articles so they are ready for analysis. This
task covers cleaning only, following the lecture notebook "Data
Preprocessing for Scraped News Articles". No machine learning is done
here. The raw data is never changed: cleaning writes new tables and
keeps the raw values beside the cleaned ones.

## Input and output

All data lives in a PostgreSQL database (`newsdb`). The database
itself is never uploaded to GitHub; the code and the report in this
folder are the portable record.

| Table / file | Rows | What it holds |
|---|---|---|
| `articles` (input, raw) | 101,000 | Every scraped article, exactly as saved |
| `articles_clean` (output) | 100,087 | Articles that passed cleaning |
| `articles_rejected` (output) | 913 | Rows that failed cleaning, with a reason |
| `preprocessing_report.json` | — | Counts and flags from the run |

Verified: **100,087 clean + 913 rejected = 101,000 raw, exactly.**

## Cleaning rules

- A row is clean only if it has a valid `http(s)` URL, a non-empty
  title and non-empty content.
- Missing author or missing published time is **flagged only** — the
  row is kept, and the field is never filled with "Unknown".
- Content is never invented or guessed.
- Duplicate titles are **flagged, not deleted**.
- Raw values are kept in `*_raw` columns next to the cleaned columns.

## What the run found

| Check | Rows |
|---|---|
| Rejected, all with reason `empty_content` | 913 |
| Clean rows with short content (under 200 characters) | 2,385 |
| Clean rows with missing author | 17,417 |
| Clean rows with missing or unparseable published time | 19,320 |
| Clean rows with a duplicate title | 4 |

## Files in this folder

- `preprocess_clean.py` — the cleaning script. Reads the raw
  `articles` table only and writes `articles_clean`,
  `articles_rejected` and `preprocessing_report.json`.
- `preprocessing_report.json` — the counts and flags from the run.
- `README.md` — this report.

## How to run it

```bash
python preprocess_clean.py
```

The script needs PostgreSQL running on `localhost:5432` with the
`newsdb` database, and the password in the `PGPASSWORD` environment
variable. It only reads the raw table; it never edits or deletes
raw rows.
