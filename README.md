# Pre2-YumnaAziz — AI/ML Pre-Internship

A collection of tasks and projects completed during my AI/ML
pre-internship. Each task lives in its own folder, and each folder
has its own README with the method, the results, and how to run it.

## Tasks

- **Task-01-Article-Scraping — 10,000-Article Scraping Project**
  Threaded web scraping from 30 news sources using requests,
  BeautifulSoup, feedparser, and a real browser for guarded sites.
  This was my own extra work, not a trainer-assigned task, so it
  keeps its original folder name and takes no Task number.

- **Task_2 — 100,000-Article Scraping Project**
  Async web scraping with no limit on the number of sources, stored
  in both split CSV files and a PostgreSQL database. Discovery is by
  each source's own RSS feeds and sitemaps only. Final result:
  101,000 rows in total — 100,087 real articles and 913
  fallback/metadata rows.

- **Task_3 — Preprocessing: Cleaning the Scraped Articles**
  Cleaning only. Raw data is never changed: 100,087 rows clean,
  913 rejected (all empty content).

- **Task_4 — Data Validation and Quality Assessment**
  Validation rules (field, type, URL, time, text, duplicate) and
  fixing: accept rate rose from 96,176 to 97,794 rows, with
  0 quarantined.

- **Task_5 — Enrichment: Domain and Category Columns**
  Domain from the URL with a regular expression (100,085 rows);
  category for 99,985 of 100,085 rows with the Groq API
  (model `openai/gpt-oss-20b`).

- **Task_6 — Feature Engineering (Beginner: up to TF-IDF)**
  Text normalization, title/body numerical features, URL/domain
  features, date/time features, categorical encoding, Bag of Words
  and TF-IDF. Embeddings and later steps are not done yet.

- **Task_7 — ML Models: Training and Accuracy**
  Seven models trained to predict the article category. Best
  accuracy 0.811 (MLP and Logistic Regression tied). Includes an
  interactive script: type a line, get its predicted category.

- **Task_8 — AutoML Libraries Comparison**
  Six AutoML libraries tested separately on the same task. Best:
  PyCaret 0.823, then lazypredict 0.820, H2O 0.816, AutoGluon
  0.815, FLAML 0.809, TPOT 0.797.

  - **[NewsFlow-Pipeline](NewsFlow-Pipeline) — End-to-End News Article Processing, Clustering and Classification Pipeline**

  End-to-end pipeline on 50,551 cleaned news articles: scraping, cleaning,
  LLM summaries, feature engineering, clustering into 8 labels, and a
  fine-tuned RoBERTa classifier — 89.99% test accuracy.

## Notes

- The PostgreSQL database itself is never uploaded to GitHub. The
  CSV files in each task folder are the portable copy of the data.
- The 1,000-article scraping project (Task_1) is not in this
  repository yet; it will be added with its code and data.
- A task marked Work in Progress is still being extended; its
  folder README states the current progress and what remains.
