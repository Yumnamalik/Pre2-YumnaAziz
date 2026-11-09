# Task 6 — Feature Engineering (Beginner: up to TF-IDF)

**Status: BEGINNER PART COMPLETED 30 October 2026 — everything up to
the embeddings section. Embeddings and everything after them are NOT
done yet (not taught yet).**

## The task

Turn the cleaned, enriched news articles into numerical features
that a machine learning model can use, following the lecture
notebook "Feature Engineering for Scraped News Articles". The
trainer's plan is beginner first, then intermediate, then advanced.
This folder holds the beginner part only.

## What was done (beginner part)

- **Text normalization:** lowercasing, removing punctuation and
  extra spaces, handling missing values.
- **Title features:** title length (words and characters), word
  counts, question marks, exclamation marks.
- **Body features:** content length, word counts, sentence counts,
  average word length.
- **URL and domain features:** domain from the URL, URL length,
  URL parts.
- **Date and time features:** year, month, day, weekday and hour
  from the published time.
- **Categorical encoding:** domain and category turned into numbers.
- **Bag of Words and TF-IDF:** word counts and TF-IDF vectors for
  the title and the body separately (up to 10,000 features for the
  title, n-grams included).

## Stop point — NOT done yet

Section 12 (embeddings, sentence-transformers, 384 dimensions) and
everything after it — statistical features, scaling, feature
selection and the leakage-safe pipeline — are **not applied yet**,
because ma'am has not taught them. Do not run those cells.

The article "Attention Is All You Need" (Vaswani et al., 2017,
arXiv:1706.03762) was read to **understand** embeddings and
attention only. Its PDF is not included in this folder.

## Files in this folder

- `LimeoX_Feature_Engineering_Scraped_News.ipynb` — the notebook
  with all beginner feature engineering (features live in the
  notebook, not in the CSV).
- `export_feature_csv.py` — exports the input CSV from Postgres
  (`articles_enriched`) for the notebook.
- `README.md` — this report.

## How to run it

```bash
python export_feature_csv.py --limit 5000   # sample, or no flag for all rows
```

Then open the notebook in VS Code and run the cells in order,
stopping before the embeddings section. The notebook expects a
file called `news_data.csv` in the same folder. The database
(`newsdb`) is not uploaded to GitHub.
