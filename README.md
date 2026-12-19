# Pre2-YumnaAziz — AI/ML Pre-Internship

A collection of tasks and projects completed during my AI/ML
pre-internship. Each task lives in its own folder. This README is
the index: what each task was, what was done, and the main result.

## Tasks

- **[Task-01-Article-Scraping](Task-01-Article-Scraping) — 10,000-Article Scraping Project**

  Threaded web scraping from 30 news sources using requests,
  BeautifulSoup, feedparser, and a real browser for guarded sites.
  Final result: 9,841 real articles (the gap to 10,000 is reported
  honestly, not filled with duplicates). This was my own extra
  work, not a trainer-assigned task, so it keeps its original
  folder name and takes no Task number.

- **[Task_2](Task_2) — 100,000-Article Scraping Project**

  Async web scraping with no limit on the number of sources, stored
  in both split CSV files and a PostgreSQL database. Discovery is by
  each source's own RSS feeds and sitemaps only. Final result:
  101,000 rows in total — 100,087 real articles and 913
  fallback/metadata rows.

- **[Task_3](Task_3) — Preprocessing: Cleaning the Scraped Articles**

  Cleaning only. Raw data is never changed: 100,087 rows clean,
  913 rejected (all empty content).

- **[Task_4](Task_4) — Data Validation and Quality Assessment**

  Validation rules (field, type, URL, time, text, duplicate) and
  fixing: accept rate rose from 96,176 to 97,794 rows, with
  0 quarantined.

- **[Task_5](Task_5) — Enrichment: Domain and Category Columns**

  Domain from the URL with a regular expression (100,085 rows);
  category for all 100,085 rows with the Groq API
  (model `openai/gpt-oss-20b`). Five categories: politics,
  Technology, health, Market/Stock, energy.

- **[Task_6](Task_6) — Feature Engineering (Beginner: up to TF-IDF)**

  Text normalization, title/body numerical features, URL/domain
  features, date/time features, categorical encoding, Bag of Words
  and TF-IDF.

- **[Task_7](Task_7) — ML Models: Training and Accuracy**

  Seven models trained to predict the article category. Best
  accuracy 0.811 (MLP and Logistic Regression tied). Includes an
  interactive script: type a line, get its predicted category.

- **[Task_8](Task_8) — AutoML Libraries Comparison**

  Six AutoML libraries tested separately on the same task. Best:
  PyCaret 0.823, then lazypredict 0.820, H2O 0.816, AutoGluon
  0.815, FLAML 0.809, TPOT 0.797.

- **[Task_9](Task_9) — PCA and Clustering of News Articles**

  Unsupervised learning: TF-IDF (500 features) on a 5,000-article
  sample, PCA with the number of dimensions decided from the
  variance curve, then K-Means with K decided from the silhouette
  score. Three runs, each fixing what the previous run showed.
  Honest finding: the clusters follow language and source style
  (for example NPR articles versus the rest), not the 5 topic
  categories — the categories do not form natural clusters in
  TF-IDF space.

- **[Task_10](Task_10) — Reinforcement Learning: Q-Learning**

  Q-learning implemented from scratch in pure Python on a 4x4 grid
  world (start, goal +10, pit -10, step -1). After 500 episodes the
  average reward improved from -19.1 to +3.8, and the learned
  policy reaches the goal in the optimal 6 steps.

- **[Task_11](Task_11) — Deep Learning: Custom Model in NumPy**

  A neural network (MLP) built from scratch in NumPy — forward
  pass, backpropagation and the Adam optimizer written by hand, no
  deep-learning framework. Architecture 2000 → 128 → 64 → 5,
  trained on the news category task (80,068 train / 20,017 test).
  Best test accuracy 0.8103, matching the sklearn models of Task_7.

- **[Task_12](Task_12) — CNN Basics: Sobel Edge Detection**

  Convolution by hand: one image converted to grayscale, then Sobel
  edge detection with different kernel sizes (3x3, 5x5), strides
  (1, 2) and padding modes (same, valid), checking the output size
  of each variant. Tested on a generated test image and a real
  photo.

- **[NewsFlow-Pipeline](NewsFlow-Pipeline) — End-to-End News Article Processing, Clustering and Classification Pipeline (Project)**

  End-to-end pipeline on 50,551 cleaned news articles: scraping,
  cleaning, LLM summaries, feature engineering, clustering into
  8 labels, and a fine-tuned RoBERTa classifier — 89.99% test
  accuracy. The folder has its own detailed README, report and
  100-row data samples.

- **[Task_13](Task_13) — RAG System on Pinecone**

  A retrieval-augmented generation (RAG) system that answers
  questions about the NewsFlow project README. The README is split
  into 42 chunks, embedded with Pinecone's hosted embedding model
  (1024 dimensions) and stored in a Pinecone index; a question is
  embedded, the 5 closest chunks are retrieved, and a Groq LLM
  answers from those chunks only, with sources shown.

- **[Task_14](Task_14) — LlamaIndex Agent with MCP Servers**

  An AI agent (Google Colab notebook) that chooses its own tools:
  Tavily web search, a SQLite database of 100 students, and two
  MCP servers — a filesystem MCP server (the agent creates and
  edits files in Google Drive) and the Firecrawl MCP server
  (the agent scrapes websites and saves the result to Drive).

- **[Task_15](Task_15) — LangGraph Essay Workflow**

  A fixed-order workflow built with LangGraph: title and
  description go in, and five steps (outline → introduction →
  body with headings and subheadings → conclusion → assemble)
  produce a complete essay. Uses the Gemini API.

## Notes

- The PostgreSQL database itself is never uploaded to GitHub. The
  CSV files in each task folder are the portable copy of the data.
- API keys are never stored in this repository. Scripts read them
  from environment variables, and notebooks ask for them with
  `getpass`.
- Large datasets are uploaded as 100-row samples only; full data
  stays in the local database and CSV files.
- The 1,000-article scraping project (Task_1) is not in this
  repository yet; it will be added with its code and data.
