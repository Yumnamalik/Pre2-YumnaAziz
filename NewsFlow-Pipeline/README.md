# NewsFlow Pipeline — News Article Processing, Clustering and Classification

End-to-end pipeline for news articles: scraping, cleaning, LLM summarization,
feature engineering, clustering, cluster labeling, transformer fine-tuning and
evaluation. Trainer-assigned project (the trainer's brief for it is called PRD). All counts below are real counts from the
runs; nothing is rounded up or fabricated.

![Pipeline diagram](NewsFlow Pipeline 9 Steps.png)

## Result at a glance

| Item | Result |
| --- | --- |
| Clean articles | 50,551 |
| Cluster labels | 10 |
| Split (trainer's rule) | 70% train / 10% validation / 20% test |
| Train rows (balanced) | 57,080 (5,708 per label) |
| Validation rows | 5,056 |
| Test rows | 10,111 |
| Best model | BERT-base, test accuracy **88.29%**, macro F1 **0.8794** |
| Second model | DistilBERT, test accuracy 88.04%, macro F1 0.8771 |

The 90% accuracy target was **not** reached. The honest reason is in
[Why not 90%?](#why-not-90) below: the limit is the cluster labels
themselves, not the model size.

## Pipeline (9 steps)

| Step | What was done | Output |
| --- | --- | --- |
| 1. Scraping | Reused already-scraped articles (100,087). A fresh scrape (38,508 rows) was also run as documented Step 1 work; it could not stand alone (politics and health nearly empty), so the pipeline uses the old balanced set. | `Scraping/` |
| 2. Cleaning | Load, drop empty rows, clean HTML and spaces (originals kept), drop content under 200 characters, drop duplicate content and invalid URLs, standardise dates to ISO (unparseable dates flagged, not guessed), flag missing author/time. 52,000 selected, 1,449 duplicate-content rows dropped. | `Processed_Data/` (50,551 rows) |
| 3. Summarization | BART (`sshleifer/distilbart-cnn-12-6`) summary per article. 50,551 / 50,551 done, 0 failed. | `Processed_Data/processed_data.csv` |
| 4. Save | Cleaned articles + summaries saved as the processed dataset. | `Processed_Data/processed_data.csv` |
| 5. Feature engineering | Sentence embeddings (`all-MiniLM-L6-v2`, 384-dim) + PCA to 50 dims (variance 0.497). TF-IDF 500 + PCA 50 (variance 0.276) was also computed as a backup comparison. | `Processed_Data/features.npz` (not uploaded, see below) |
| 6. Clustering | K-Means on embeddings, K = 10 (silhouette 0.0665). DBSCAN was compared on a sample (10 clusters, 21% noise) and not used. | `Cluster_Data/cluster_data.csv` |
| 7. Cluster labeling | Labels from Groq LLM (`openai/gpt-oss-20b`) on top words + sample titles, then verified label by label (5 samples + top words + per-cluster silhouette). 8 labels kept, 2 corrected: a "local news" label was really mixed news, and an "NFL betting" label was really sports news. | `Cluster_Data/` |
| 8. Transformer fine-tune | Title + summary as input, cluster label as target. DistilBERT (3 epochs) and BERT-base (4 epochs), batch 32, learning rate 2e-5, trained on Kaggle GPU (Tesla T4). | `Model_Result/` (models not uploaded, see below) |
| 9. Evaluation | Test-set accuracy, precision, recall, macro F1, per-label report and confusion matrix. Results are in [Results](#results) below. | `Model_Result/test_report.txt` (summarised below) |

## Labels (from Step 7, verified)

| Label | Articles |
| --- | --- |
| Russia-Ukraine Conflict | 3,320 |
| Entertainment Media | 5,816 |
| Health & Disease Research | 6,253 |
| Mixed News | 4,585 |
| AI Business Impact | 3,396 |
| Climate & Energy News | 8,155 |
| Financial Markets Trends | 6,177 |
| Sports News | 3,239 |
| Free Cross-Platform Apps | 4,659 |
| Political Legal News | 4,951 |
| **Total** | **50,551** |

## Split

Trainer's rule: 80% training / 20% test, and if validation is used, its 10%
comes out of the training data. So the split is **train 70% / validation 10% /
test 20%**, stratified by label (every label keeps the same share in each
split), seed 42:

| Split | Rows |
| --- | --- |
| Train (before balancing) | 35,384 |
| Train (after balancing) | 57,080 (every label duplicated up to 5,708) |
| Validation | 5,056 |
| Test | 10,111 |

Balancing duplicated minority-label rows in the **train split only**, after the
split. Validation and test were never touched, so the evaluation stays honest.
The train count (57,080) is higher than the real train rows (35,384) because
it contains duplicated copies, not new articles.

## Results

### Model comparison (test set, 10,111 rows)

| Model | Epochs | Max length | Test accuracy | Precision | Recall | Macro F1 |
| --- | --- | --- | --- | --- | --- | --- |
| DistilBERT | 3 | 128 | 0.8804 | 0.8766 | 0.8779 | 0.8771 |
| **BERT-base** | **4** | **256** | **0.8829** | **0.8797** | **0.8793** | **0.8794** |

Validation accuracy per epoch, BERT-base: 87.26%, 87.88%, 87.92%, 88.09%
(best: epoch 4). DistilBERT: 87.18%, 87.74%, 87.95% (best: epoch 3).

### Per-label F1 (BERT-base, test set)

| Label | F1 | Support |
| --- | --- | --- |
| Climate & Energy News | 0.95 | 1,631 |
| Sports News | 0.94 | 648 |
| Health & Disease Research | 0.89 | 1,251 |
| Entertainment Media | 0.87 | 1,163 |
| Free Cross-Platform Apps | 0.87 | 932 |
| Russia-Ukraine Conflict | 0.87 | 664 |
| Financial Markets Trends | 0.86 | 1,236 |
| AI Business Impact | 0.85 | 679 |
| Mixed News | 0.85 | 917 |
| Political Legal News | 0.85 | 990 |

### Why not 90%?

The limit is the labels, not the model. The clusters overlap
(silhouette 0.0665), so some articles sit between two labels: Mixed News is
mixed by definition, and Political Legal News overlaps with Russia-Ukraine
Conflict and Financial Markets Trends. The bigger model (BERT-base, 110M
parameters vs DistilBERT 66M), longer input (256 vs 128 tokens) and an extra
epoch added only +0.25% test accuracy. By epoch 4 the training loss was 0.04
while the validation loss had risen to 1.02, which means the model was
memorising training rows instead of learning anything new. More epochs or a
bigger model will not fix label overlap; cleaner labels would.

## Experiments (described here, not uploaded)

As the trainer directed, experiment files are **not** in this repository.
Their results are reported here instead:

- **Features:** TF-IDF 500 + PCA 50 (variance 0.276) vs embeddings 384-dim +
  PCA 50 (variance 0.497). Embeddings kept.
- **Clustering:** K-Means K = 10 (silhouette 0.0665) vs DBSCAN (10 clusters,
  21% noise on a sample). K-Means kept.
- **Labeling:** Groq LLM labels verified label by label; 2 of 10 labels
  corrected (see Step 7 above).
- **Split:** first run 70/15/15, re-run to the trainer's 70/10/20 rule
  (test stays 20%, validation 10% taken from training data).
- **Models:** DistilBERT 88.04% vs BERT-base 88.29% test accuracy
  (table above). BERT-base is the final model.
- **Confusion:** no single dominant error pair. The most confused pairs are
  small and spread out (for example Financial Markets Trends predicted as
  Free Cross-Platform Apps, and Mixed News predicted as Political Legal
  News), which again points to overlapping labels rather than one bad class.

## What is NOT in this repository (and why)

- **Full CSV data.** Only a 100-row sample of each main CSV is uploaded
  (`*_SAMPLE_100rows.csv`), as the trainer directed. The full files
  (50,551 rows) are too large to review here and stay in the local project.
- **Model and checkpoint files** (`best_model/`, `checkpoint-*/`,
  `model.safetensors`). Hundreds of megabytes each; GitHub rejects files
  over 100 MB. The trained weights are stored locally in `Model_Result/`.
- **Feature files** (`features.npz`, `embeddings.npz`). Binary, large, and
  reproducible from the code in this repository.
- **Training logs and per-row predictions** (`train.log`, `test.log`,
  `test_predictions.csv`). Their contents are summarised in
  [Results](#results) above; the files stay local.

## How to reproduce

1. Place the full data files in the matching folders (the 100-row samples
   show the exact columns: `id, title_clean, summary, label`).
2. Run the cleaning script, then summarisation, features, clustering and
   labeling in step order (see the [Pipeline](#pipeline-9-steps) table).
3. Split the data:
   `py -3.14 Preprocessing\split.py`
   (stratified 70/10/20, seed 42, train-only balancing).
4. Train on Kaggle (GPU T4, Internet ON) with the training notebook:
   attach the dataset with `train.csv`, `val.csv`, `test.csv`, run the cells
   in order. Config: `bert-base-uncased`, 4 epochs, batch 32,
   learning rate 2e-5, max length 256.
5. Evaluate on the test set and save the report, predictions and logs to
   `Model_Result/`. Download the outputs from the live session immediately
   after training; do not leave the session idle (Kaggle restarts idle
   sessions and the saved model is lost).

Python 3.14 is used for the scikit-learn steps. The Groq API key used for
cluster labeling is **not** in this repository; set `GROQ_API_KEY` in your
own environment.

## Folder contents

The layout mirrors the project pipeline, one folder per step:
`Scraping/`, `Scraper_Data/`, `Data_Clean/`, `Clean_Data/`,
`Processed_Data/`, `Preprocessing/`, `Cluster_Data/`, `Train-Test_Data/`,
`Model_Result/`. Each data folder holds a 100-row sample
(`*_SAMPLE_100rows.csv`) instead of the full file. The pipeline diagram
(`NewsFlow Pipeline 9 Steps.png`) is also in this folder.
