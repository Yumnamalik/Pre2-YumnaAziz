# Task 5 — Enrichment: Domain and Category Columns

**Status: COMPLETED 7 November 2026 — domain on 100,085 / 100,085 rows; category on 99,985 / 100,085 rows (99.9%), 100 rows still unlabelled.**

## The task

Add two new columns to the cleaned news data:

1. **domain** — the website domain taken from each article's URL
   with a regular expression.
2. **category** — one of five categories for every article
   (Market/Stock, Technology, health, energy, politics), assigned
   with an API key and prompt engineering.

A new table, `articles_enriched`, holds the result. The earlier
tables were never modified.

## Domain

`add_domain.py` extracts the domain from the URL with a regular
expression (for example `https://www.bbc.com/news/...` gives
`bbc.com`). Result: **100,085 rows with a domain, 0 without.**
Largest domains: bbc.com (6,653), techcrunch.com (3,686),
npr.org (3,195).

## Category

`categorize_groq.py` sends article titles to a language model in
batches and writes the returned category into the table.

- **Model:** `openai/gpt-oss-20b` through the Groq API.
- **Honest note:** the task first tried Grok, but a free Grok API key
  was not available on this account (it needs a payment method), so
  Groq was used instead, with the same method.
- **Prompt:** the five category names with one-line meanings, plus
  rules (classify by meaning, output only the category name, never
  guess "Other", pick the closest one if several fit).
- **Failures stay empty:** any title the model refused or failed on
  was left `NULL`, never guessed. That is why 100 rows are still
  unlabelled; they can be finished with a small batch run
  (`--batch-size 10 --delay 25 --limit 100`).

Final mix: politics 57,223, Technology 18,161, health 11,954,
Market/Stock 9,585, energy 3,062.

## Files in this folder

- `add_domain.py` — adds the domain column.
- `categorize_groq.py` — adds the category column (batched, with
  key rotation and resume from the database itself).
- `test_groq_key.py` — checks that a Groq key works before a run.
- `README.md` — this report.

## How to run it

```bash
python add_domain.py
python test_groq_key.py
python categorize_groq.py --batch-size 50 --delay 25
```

The Groq key is read from the `GROQ_API_KEY` environment variable
only. It is never written in the code. The scripts need PostgreSQL
running on `localhost:5432` with the `newsdb` database, and the
password in the `PGPASSWORD` environment variable.
