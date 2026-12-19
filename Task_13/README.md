# NewsFlow Pipeline — News Article Processing, Clustering and Classification

## Project overview

NewsFlow Pipeline is an end-to-end data pipeline for news articles. It takes
raw scraped news articles and turns them into a trained text classifier,
without any manual labelling. The pipeline has nine steps: scraping,
cleaning, summarization, saving, feature engineering, clustering, cluster
labeling, transformer fine-tuning, and evaluation.

The core idea is simple. Nobody labelled the articles by hand. Instead, the
articles were grouped into clusters by meaning (Step 6), each cluster was
given a human-readable name by a large language model and then verified by a
human (Step 7), and a transformer model was trained to predict that cluster
label from an article's title and summary (Step 8). The final model,
RoBERTa, reached 89.99% test accuracy.

This is a trainer-assigned internship project. The trainer's brief for the
project is called PRD. The project name chosen by the author is NewsFlow
Pipeline. All counts in this document are real counts from the runs; nothing
is rounded up or fabricated. Shortfalls and mistakes are reported openly,
together with how they were found and fixed.

## Result at a glance

| Item | Result |
| --- | --- |
| Clean articles | 50,551 |
| Articles after the label fix | 45,966 |
| Cluster labels (final) | 8 |
| Split (trainer's rule) | 70% train / 10% validation / 20% test |
| Train rows (balanced) | 45,664 (5,708 per label) |
| Validation rows | 4,597 |
| Test rows | 9,194 |
| Best model | RoBERTa, test accuracy 89.99%, macro F1 0.8972 |
| Second model | BERT-base, test accuracy 88.29%, macro F1 0.8794 |
| Third model | DistilBERT, test accuracy 88.04%, macro F1 0.8771 |

The 90% accuracy target was essentially reached. Validation accuracy crossed
90% at epoch 3 (90.15%) and test accuracy landed at 89.99% — one prediction
short of 90.00% (8,274 of 9,194 correct; 8,275 would be 90.00%). Part of the
gain over BERT-base comes from the label fix, which removed the hardest label
and merged two overlapping ones, so the task itself became easier. This is
explained honestly in the section "About the 90% target".

## The dataset

### Source data

The pipeline reuses articles that were scraped in an earlier internship task:
100,087 real news articles. A fresh scrape was also run as documented Step 1
work (38,508 rows), but it could not stand alone because some categories,
such as politics and health, were nearly empty in it. The final pipeline
therefore uses the older, balanced article set, and the fresh scrape remains
documented as Step 1 work only.

### Balanced selection

From the article pool, 52,000 articles were selected in a balanced way, so
that no single category dominates the data. The balancing used five
categories: politics, Technology, health, energy, and Market/Stock. Two
category top-ups were scraped to make the balance possible: 7,611 energy
articles (Carbon Brief 2,367; Oilprice 256; Inside Climate News 4,988) and 47
BBC Business market articles.

Important: these five categories were used only to balance the selection.
They are not the classification labels. The classification target is the
cluster label discovered in Steps 6 and 7.

### Data cleaning (Step 2)

Cleaning started from the 52,000 selected articles:

- Empty title or content rows removed: 0 found.
- Content shorter than 200 characters removed: 0 found.
- Duplicate-content rows removed (first copy kept): 1,449.
- Duplicate URLs removed: 0 found.
- Invalid URLs removed: 0 found.
- HTML tags, scripts, and extra whitespace were cleaned into new columns
  (`title_clean`, `content_clean`); the original text was kept.
- Dates were standardised to ISO format. Dates that could not be parsed were
  flagged, never guessed: 9,320 rows had no parseable publication time and
  were kept with a flag.
- Missing author: 7,498 rows, flagged and kept.

Final cleaned dataset: 50,551 valid articles.

## Pipeline steps in detail

### Step 1 — Scraping

Two scraping efforts are documented.

The fresh scrape and the category top-ups used Python `requests` for
downloading, BeautifulSoup (`bs4`) for HTML parsing, and `feedparser` for RSS
feeds, discovering articles through RSS feeds and sitemaps. Downloads ran in
parallel with `ThreadPoolExecutor(max_workers=8)` — eight worker threads,
each pausing 0.5 seconds between requests to stay polite to the websites. No
browser was used in this phase.

The original 100,000-article scrape, whose data the pipeline reuses, used
`asyncio` with `aiohttp`, allowing up to 100 simultaneous downloads but at
most 2 simultaneous requests to any single website, so no site was
overloaded. HTML parsing ran on a separate thread pool of 4 workers. Requests
timed out after 15 seconds and were retried at most 3 times. Sites that
required a real browser were handled with Playwright in a separate phase.

### Step 2 — Cleaning

See "Data cleaning" above. Output: `Clean_Data/clean_data.csv` with 50,551
rows.

### Step 3 — Summarization

Every article needed a short summary, because the classifier input is title
plus summary, not the full article text.

Summaries were generated with BART (`sshleifer/distilbart-cnn-12-6`), a
transformer summarization model, running on a Kaggle GPU. The input was the
article title plus content, truncated to 1,024 tokens. Each summary is at
most 5 sentences. All 50,551 articles were summarized successfully, with 0
failures. The average summary length is about 53 words.

A large language model (LLM) API was not used for summarization, because
50,551 articles would need about 50,551 API calls, which is impractical on a
free tier of roughly 200,000 tokens per day. BART running on a GPU was the
right tool for this bulk job. An extractive backup summary (first sentences
of the article, at most 3 sentences and 600 characters) was also generated
before the BART run, so the pipeline always had a usable summary column.

### Step 4 — Save

The cleaned articles together with their summaries were saved as the
processed dataset: `Processed_Data/processed_data.csv`.

### Step 5 — Feature engineering

To cluster articles by meaning, each article's text first had to become
numbers. Two methods were compared:

- TF-IDF (500 word features) followed by PCA down to 50 dimensions. The 50
  dimensions kept only 27.6% of the variance (explained variance 0.276).
- Sentence embeddings with the model `all-MiniLM-L6-v2`, which turns each
  article into a 384-number vector that captures meaning, followed by PCA
  down to 50 dimensions. The 50 dimensions kept 49.7% of the variance
  (explained variance 0.497).

The embeddings won, so the final feature matrix is the embeddings version:
50,551 articles by 50 numbers. Reducing 384 dimensions to 50 loses 50.3% of
the representation variance, but no articles (rows) are lost. Keeping 100
dimensions would have retained 70.1% of the variance. The TF-IDF features
were kept as a backup comparison.

### Step 6 — Clustering

Articles were grouped with K-Means clustering on the 50-dimensional
embedding features. The number of clusters K was searched from 8 to 12, and
each K was scored with the silhouette score (higher is better), calculated
on a 5,000-article sample for speed:

| K | Silhouette score |
| --- | --- |
| 8 | 0.0657 |
| 9 | 0.0652 |
| 10 | 0.0665 (best) |
| 11 | 0.0593 |
| 12 | 0.0603 |

K = 10 was chosen because it had the highest silhouette score (0.0665) and a
Davies-Bouldin index of about 3.12. K-Means used `random_state=42` and
`n_init=10`. The ten clusters ranged in size from 3,239 to 8,155 articles,
with no giant cluster.

DBSCAN was also tried as a comparison. At eps = 0.605 it found 10 clusters
but left about 21% of the articles as noise (unassigned). Because every
article needs a label for the classifier, DBSCAN was not used; the final
labels come from K-Means.

### Step 7 — Cluster labeling

Clusters are just groups of numbers; they need names. For each cluster, the
top 10 words and 10 randomly sampled articles (title plus summary, seed 42)
were sent to an LLM — Groq, model `openai/gpt-oss-20b` — in one API call per
cluster, about 10 calls in total. The LLM returned a draft label and a
one-line description for each cluster. This is where an LLM makes sense: the
number of calls is tiny.

The draft labels were then verified by a human, label by label, using the top
words, 5 sample articles per cluster, and the mean per-cluster silhouette
score. Two of the ten labels were wrong and were corrected:

- One cluster was labelled "Nagpur Local News", but its sample articles were
  unrelated to each other (for example a car death and a newspaper riddle);
  only the top words were about Nagpur. It was renamed "Mixed News". It also
  had the lowest per-cluster silhouette (about 0.0115), confirming it was not
  one clean topic.
- One cluster was labelled "NFL Betting Preview", but its samples also
  contained golf and tennis. The label was too narrow, so it was renamed
  "Sports News".

The original ten cluster labels and their sizes were:

| Cluster label | Articles |
| --- | --- |
| Climate & Energy News | 8,155 |
| Health & Disease Research | 6,253 |
| Financial Markets Trends | 6,177 |
| Entertainment Media | 5,816 |
| Political Legal News | 4,951 |
| Free Cross-Platform Apps | 4,659 |
| Mixed News | 4,585 |
| AI Business Impact | 3,396 |
| Russia-Ukraine Conflict | 3,320 |
| Sports News | 3,239 |

### The label fix

After the first models were trained (DistilBERT and BERT-base), the labels
were checked again, because the prediction errors were spread across
overlapping clusters rather than concentrated in one bad class. Two changes
were made, and both are reported openly:

- Mixed News was dropped (4,585 rows). Before dropping it, the Mixed rows
  were re-clustered on their own (K = 2 to 5) to check whether a clean new
  category was hiding inside them. No clean sub-cluster was found: the
  silhouette scores were very low at every K (0.074, 0.064, 0.050, 0.052),
  and the groups that appeared were defined by the news source (for example
  one city newspaper) or by a loose theme, not by one topic. So all of Mixed
  News was dropped.
- "AI Business Impact" (3,396 rows) and "Free Cross-Platform Apps" (4,659
  rows) were merged into one label, "Technology & Apps" (8,055 rows), because
  both were generic technology news with no clean boundary between them.

One honest detail about the merge: the first merge script merged only 3,396
rows, because the label "Free Cross-Platform Apps" in the data file contains
a non-breaking hyphen (U+2011, written that way by the labelling model)
instead of a plain hyphen, so the exact text match missed it. The fixed
script normalises every dash-like character to a plain hyphen before
matching, and then merged all 8,055 rows. The original label file was never
changed; the fixed labels live in `Cluster_Data/cluster_data_v2.csv`.

After the label fix, the dataset has 45,966 articles and 8 labels:

| Label | Articles |
| --- | --- |
| Climate & Energy News | 8,155 |
| Technology & Apps | 8,055 |
| Health & Disease Research | 6,253 |
| Financial Markets Trends | 6,177 |
| Entertainment Media | 5,816 |
| Political Legal News | 4,951 |
| Russia-Ukraine Conflict | 3,320 |
| Sports News | 3,239 |
| Total | 45,966 |

### Data split

The trainer's rule: 80% training and 20% test, and if a validation set is
used, its 10% comes out of the training data. The split is therefore train
70% / validation 10% / test 20%, stratified by label (every label keeps the
same share in each split), with seed 42. The split was run on the fixed
labels:

| Split | Rows |
| --- | --- |
| Train (before balancing) | 32,175 |
| Train (after balancing) | 45,664 (every label duplicated up to 5,708) |
| Validation | 4,597 |
| Test | 9,194 |

Balancing duplicated minority-label rows in the train split only, after the
split. Validation and test were never touched, so the evaluation stays
honest. The balanced train count (45,664) is higher than the real train rows
(32,175) because it contains duplicated copies, not new articles.

### Step 8 — Transformer fine-tuning (model training)

The classifier input is the article's title plus summary; the target is the
cluster label. Three transformer models were fine-tuned and compared:

| Model | Epochs | Max length | Test rows | Test accuracy | Macro F1 |
| --- | --- | --- | --- | --- | --- |
| DistilBERT | 3 | 128 | 10,111 | 0.8804 | 0.8771 |
| BERT-base | 4 | 256 | 10,111 | 0.8829 | 0.8794 |
| RoBERTa | 4 | 256 | 9,194 | 0.8999 | 0.8972 |

DistilBERT and BERT-base were trained on the original 10 labels (10,111 test
rows). RoBERTa was trained after the label fix, on the 8 fixed labels (9,194
test rows), so the test sets are not identical; the comparison is honest, but
it is not a like-for-like run on the same test set.

Training setup, shared by all three models:

- Framework: Hugging Face `Trainer` with `AutoModelForSequenceClassification`.
- Hardware: Kaggle GPU (Tesla T4). Training on a laptop CPU would be far too
  slow.
- Batch size 32 for training, 64 for evaluation.
- Learning rate 2e-5 (0.00002), the standard fine-tuning rate for
  transformers: much higher and the model forgets its prior knowledge; much
  lower and it learns too little.
- The tokenizer of the selected model, with truncation to the max length and
  dynamic padding.
- Evaluation and checkpoint saving after every epoch
  (`eval_strategy="epoch"`, `save_strategy="epoch"`), with the best epoch
  selected by validation accuracy and loaded at the end
  (`load_best_model_at_end=True`).
- Loss function: cross-entropy loss, applied by default by Hugging Face for
  single-label multi-class classification. It was not set explicitly in the
  code.
- Activation function: GELU inside the transformer layers, built into the
  pretrained models. The classification head outputs raw scores (logits);
  softmax was applied afterwards only to report confidence, and the label
  with the highest score was chosen (argmax).
- No confidence threshold was used: every test article received the
  highest-scoring label, and none was left "unsure". Confidence was recorded
  in the predictions file but never used to filter predictions. A threshold
  could be added in a real-time system to send low-confidence articles to a
  human-review queue.

RoBERTa training took 44 minutes 46 seconds (2,856 steps). Validation
accuracy per epoch was 88.95%, 89.80%, 90.15%, 89.99%, so the best epoch was
epoch 3, not the last one. By epoch 4 the training loss had fallen to about
0.08 while the validation loss had risen to about 0.78, which means the model
was memorising training rows instead of learning anything new (overfitting) —
the same pattern seen with BERT-base, and the reason the best-epoch selection
matters.

### Step 9 — Evaluation

The test set was used once, at the end, for the honest final result: accuracy,
precision, recall, macro F1, a per-label classification report, and a
confusion matrix. The validation set was used during training to select the
best epoch. This separation is what makes the test number trustworthy.

## Results in detail

### Per-label results (RoBERTa, test set)

| Label | Precision | Recall | F1 | Support |
| --- | --- | --- | --- | --- |
| Climate & Energy News | 0.95 | 0.97 | 0.96 | 1,631 |
| Sports News | 0.95 | 0.95 | 0.95 | 648 |
| Technology & Apps | 0.90 | 0.91 | 0.91 | 1,611 |
| Health & Disease Research | 0.90 | 0.91 | 0.90 | 1,251 |
| Entertainment Media | 0.92 | 0.82 | 0.87 | 1,163 |
| Financial Markets Trends | 0.88 | 0.87 | 0.87 | 1,236 |
| Russia-Ukraine Conflict | 0.86 | 0.89 | 0.87 | 664 |
| Political Legal News | 0.83 | 0.86 | 0.85 | 990 |

Overall: accuracy 0.8999, precision 0.8974, recall 0.8977, macro F1 0.8972.
Climate & Energy News and Sports News are the cleanest labels. Political
Legal News is the weakest (F1 0.85), as it was under BERT-base. The merged
"Technology & Apps" label works well (F1 0.91, against 0.85 for AI Business
Impact and 0.87 for Free Cross-Platform Apps as separate labels under
BERT-base), which supports the decision to merge them.

### Error analysis

The remaining errors are spread out rather than caused by one bad label pair.
Out of 920 wrong predictions, the biggest confusion pairs are Financial
Markets Trends predicted as Technology & Apps (69 rows), Entertainment Media
predicted as Political Legal News (65 rows), and Entertainment Media
predicted as Health & Disease Research (51 rows). This diffuse pattern points
to overlapping cluster labels — the accuracy ceiling comes mainly from label
noise, not from model size.

### About the 90% target

The 90% target was essentially reached, but the number needs its honest
context. Validation accuracy crossed 90% at epoch 3 (90.15%), and test
accuracy landed at 89.99%, one prediction short of 90.00%. However, part of
the gain over BERT-base's 88.29% comes from the label fix itself: dropping
Mixed News removed the hardest label, and merging two overlapping labels
removed a boundary the models kept crossing. The task became easier, so the
improvement is not purely a better model.

## Design decisions

### Why was an LLM not used for classification?

Three reasons. First, cost and limits: an LLM API needs one call per article,
so classifying 50,551 articles would need about 50,551 calls, impractical on
a free tier of roughly 200,000 tokens per day. Second, the project brief
required transformer fine-tuning — a trained model, not API answers. Third, a
fine-tuned model is better for this job: it runs offline for free, classifies
thousands of articles in minutes, has learned this dataset's label
boundaries, and gives reproducible, measurable results. The LLM was used
where it belongs: cluster labeling, which needed only about 10 calls.

### Why was traditional machine learning not used for the final classification?

Machine learning was used in the pipeline: K-Means clustering and PCA are
machine learning, and in earlier internship tasks traditional ML models
(Logistic Regression and MLP on TF-IDF) were tested and reached about 0.811
accuracy. For the final classification, the brief required a transformer.
Transformers also fit text better: traditional ML on TF-IDF counts words and
does not understand that a word's meaning changes with context, while
transformers do. The earlier 0.811 and the transformer's 89.99% are not
directly comparable because the label sets differ, but the direction is clear.

### Why was Core ML not used?

Core ML is Apple's framework for running trained models inside iPhone, iPad,
and Mac apps. It is not a model and not a training tool. This project runs on
Windows and Kaggle with Python, and no mobile app was required, so Core ML
had no role.

### Why embeddings instead of TF-IDF for clustering?

Embeddings capture meaning, so articles about the same topic land near each
other even when they use different words. Measured on this data, embeddings
kept 49.7% of the variance after PCA to 50 dimensions, against 27.6% for
TF-IDF. TF-IDF is faster and easier to interpret, which is why it was kept as
a backup comparison.

## Challenges and how they were solved

- Category imbalance: solved by balanced selection plus two category
  top-up scrapes.
- A fresh scrape that could not stand alone (some categories nearly empty):
  the pipeline reused the older balanced data, and the fresh scrape stayed as
  documented Step 1 work.
- Cleaning crashed on mixed timezones: date parsing was fixed, and
  unparseable dates are flagged instead of guessed.
- Duplicate article IDs from the two top-ups (both started IDs at 900000,
  causing 35 collisions): market IDs were shifted, and the selection was
  re-run with identical counts.
- LLM free-tier limits: BART on a GPU generated all summaries; the LLM was
  used only for the roughly 10 labeling calls.
- scikit-learn blocked in some Python 3.12 virtual environments by Windows
  Application Control: scikit-learn steps run on system Python 3.14 instead;
  the security setting was not disabled.
- Two wrong cluster labels: found by human verification and corrected
  (Mixed News, Sports News).
- The non-breaking hyphen (U+2011) merge bug: the fixed script normalises
  dash-like characters before matching.
- Accuracy stuck at 88.29%: the labels were fixed (Mixed dropped after a
  sub-cluster check, two labels merged) and RoBERTa was trained, reaching
  89.99%.
- Kaggle limits (one GPU session, idle sessions restarting and losing saved
  files): outputs are downloaded immediately after training.
- Overfitting after epoch 3: the best epoch is selected by validation
  accuracy and loaded automatically.
- Diffuse prediction errors: analysed with a confusion matrix; the pattern
  showed overlapping labels, which motivated the label fix.

## Technology stack

- Language: Python.
- Scraping: requests, BeautifulSoup, feedparser, asyncio, aiohttp,
  Playwright.
- Data handling: pandas, NumPy.
- Summarization: BART (`sshleifer/distilbart-cnn-12-6`) via Hugging Face
  Transformers and PyTorch, on Kaggle GPU.
- Embeddings: sentence-transformers (`all-MiniLM-L6-v2`, 384 dimensions).
- Feature engineering and clustering: scikit-learn (TF-IDF, PCA, K-Means,
  DBSCAN).
- Cluster labeling: Groq LLM API (`openai/gpt-oss-20b`).
- Classification: Hugging Face Transformers (DistilBERT, BERT-base, RoBERTa),
  PyTorch, trained on Kaggle GPU (Tesla T4).
- Database used in the wider internship work: PostgreSQL.

## Repository contents and what is not uploaded

The repository folder mirrors the pipeline, one folder per step: `Scraping/`,
`Scraper_Data/`, `Data_Clean/`, `Clean_Data/`, `Preprocessing/`,
`Processed_Data/`, `Clustering/`, `Cluster_Data/`, `Train-Test_Data/`,
`Model/`, and `Model_Result/`, plus this README, the pipeline diagram
(`NewsFlow Pipeline 9 Steps.png`), `requirements.txt`, and `.env.example`
(placeholders only).

As the trainer directed, experiment files are described in this README
instead of being uploaded:

- Full CSV data is not uploaded; only a 100-row sample of each main CSV
  (`*_SAMPLE_100rows.csv`) is in the repository. The full files (50,551
  cleaned rows; 45,966 after the label fix) stay in the local project.
- Model and checkpoint files are not uploaded; each is hundreds of
  megabytes, and GitHub rejects files over 100 MB. The trained weights are
  stored locally in `Model_Result/`.
- Feature files (`features.npz`, `embeddings.npz`) are not uploaded; they are
  binary, large, and reproducible from the code.
- Training logs and per-row predictions are not uploaded; their contents are
  summarised in the Results sections above.
- No API keys or passwords are in the repository. The Groq API key is read
  from the `GROQ_API_KEY` environment variable.

## How to reproduce

1. Place the full data files in the matching folders. The 100-row samples
   show the exact columns: `id, title_clean, summary, label`.
2. Run the cleaning script, then summarisation, features, clustering, and
   labeling in step order.
3. Split the data on the fixed labels with the split script (stratified
   70/10/20, seed 42, train-only balancing).
4. Train on Kaggle (GPU T4, Internet ON) with the RoBERTa training notebook:
   attach only the new split dataset (`train.csv`, `val.csv`, `test.csv`),
   not the old 10-label dataset, and run the cells in order. Configuration:
   `roberta-base`, 4 epochs, batch size 32, learning rate 2e-5, max length
   256.
5. Evaluate on the test set and save the report, predictions, and logs to
   `Model_Result/`. Download the outputs from the live Kaggle session
   immediately after training; idle sessions restart and saved files are
   lost.

Python 3.14 is used for the scikit-learn steps. Set `GROQ_API_KEY` in your own
environment for the labeling step.

## Limitations

- The labels come from clustering, so they carry noise: some articles sit
  between two topics, and the classifier cannot be more accurate than the
  labels it learns from. This is the main accuracy ceiling.
- The pipeline is English-only; non-English articles were excluded during
  selection.
- The pipeline is batch/offline. It labels a fixed dataset; it does not yet
  label a live stream of incoming articles.
- Summaries are machine-generated (BART), so summary errors can reach the
  classifier input.

## Future work

- Real-time labelling: if articles arrived continuously, the design would be
  a message queue (for example Kafka) for ingestion, fast preprocessing
  (title plus first sentences instead of slow BART summaries), batched
  inference with RoBERTa or DistilBERT on multiple GPUs, a confidence
  threshold (for example 0.5) sending uncertain articles to a human-review
  queue, storage in PostgreSQL or a data lake, and monitoring with periodic
  offline re-clustering and retraining when new topics appear.
- Better labels: human-check a sample of each cluster, or use a stronger
  labeling model with more sample articles per cluster.
- More training data and a larger transformer, once the label quality
  improves.
- A small web interface or API that labels a new article's title and summary
  on demand.

## FAQ

**What does the model predict?**
The cluster label of a news article, from its title and summary. There are 8
labels, listed in the label-fix section.

**How were the labels created if nobody labelled the articles?**
Articles were clustered by meaning with K-Means on sentence embeddings. Each
cluster was named by an LLM (Groq) from its top words and sample articles,
then verified and corrected by a human. Two labels were later fixed: Mixed
News was dropped and two technology labels were merged.

**What is the best model and its accuracy?**
RoBERTa, with 89.99% test accuracy and macro F1 0.8972 on 9,194 test
articles. Validation accuracy peaked at 90.15% at epoch 3.

**Why is the test accuracy not above 90%?**
It is one prediction short of 90.00%. The remaining errors come mainly from
overlapping, noisy cluster labels rather than from the model.

**Which label is weakest and which is strongest?**
Political Legal News is weakest (F1 0.85). Climate & Energy News (F1 0.96)
and Sports News (F1 0.95) are strongest.

**How many articles were used?**
50,551 clean articles; 45,966 after the label fix. The split is 32,175 real
train rows (balanced to 45,664), 4,597 validation, and 9,194 test.

**What input does the classifier take?**
The article title plus its BART summary, tokenized and truncated to 256
tokens for RoBERTa.

**Was an LLM used?**
Yes, for cluster labeling only: Groq (`openai/gpt-oss-20b`), about 10 API
calls. Summaries were generated by BART on a GPU, and classification is done
by the fine-tuned RoBERTa model, not by an LLM.

**What loss and activation functions were used?**
Cross-entropy loss (Hugging Face default for classification) and GELU
activations inside the transformer. Predictions use argmax over the class
scores; no confidence threshold was applied.

**Where is the data and the trained model?**
Only 100-row samples are in the repository, as the trainer directed. The full
data and model weights stay in the local project because of their size.
