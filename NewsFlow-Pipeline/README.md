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
| Articles after the label fix | 45,966 |
| Cluster labels | 8 |
| Split (trainer's rule) | 70% train / 10% validation / 20% test |
| Train rows (balanced) | 45,664 (5,708 per label) |
| Validation rows | 4,597 |
| Test rows | 9,194 |
| Best model | RoBERTa, test accuracy **89.99%**, macro F1 **0.8972** |
| Second model | BERT-base, test accuracy 88.29%, macro F1 0.8794 |
| Third model | DistilBERT, test accuracy 88.04%, macro F1 0.8771 |

The 90% accuracy target was **essentially reached**: validation accuracy
crossed it at 90.15% (epoch 3) and test accuracy landed at 89.99% — one
prediction short of 90.00% (8,274 of 9,194 correct; 8,275 would be 90.00%).
Read the honest note in [About the 90% target](#about-the-90-target) below:
part of the gain over BERT comes from the label fix, which removed the
hardest label and merged two overlapping ones, so the task itself became
easier.

## Pipeline (9 steps)

| Step | What was done | Output |
| --- | --- | --- |
| 1. Scraping | Reused already-scraped articles (100,087). A fresh scrape (38,508 rows) was also run as documented Step 1 work; it could not stand alone (politics and health nearly empty), so the pipeline uses the old balanced set. | `Scraping/` |
| 2. Cleaning | Load, drop empty rows, clean HTML and spaces (originals kept), drop content under 200 characters, drop duplicate content and invalid URLs, standardise dates to ISO (unparseable dates flagged, not guessed), flag missing author/time. 52,000 selected, 1,449 duplicate-content rows dropped. | `Processed_Data/` (50,551 rows) |
| 3. Summarization | BART (`sshleifer/distilbart-cnn-12-6`) summary per article. 50,551 / 50,551 done, 0 failed. | `Processed_Data/processed_data.csv` |
| 4. Save | Cleaned articles + summaries saved as the processed dataset. | `Processed_Data/processed_data.csv` |
| 5. Feature engineering | Sentence embeddings (`all-MiniLM-L6-v2`, 384-dim) + PCA to 50 dims (variance 0.497). TF-IDF 500 + PCA 50 (variance 0.276) was also computed as a backup comparison. | `Processed_Data/features.npz` (not uploaded, see below) |
| 6. Clustering | K-Means on embeddings, K = 10 (silhouette 0.0665). DBSCAN was compared on a sample (10 clusters, 21% noise) and not used. | `Cluster_Data/cluster_data.csv` |
| 7. Cluster labeling | Labels from Groq LLM (`openai/gpt-oss-20b`) on top words + sample titles, then verified label by label (5 samples + top words + per-cluster silhouette). 8 labels kept, 2 corrected: a "local news" label was really mixed news, and an "NFL betting" label was really sports news. After the first model runs, the labels were fixed again (see [The label fix](#the-label-fix)): Mixed News dropped, two labels merged, leaving 8 labels. | `Cluster_Data/` |
| 8. Transformer fine-tune | Title + summary as input, cluster label as target. DistilBERT (3 epochs), BERT-base (4 epochs) and RoBERTa (4 epochs), batch 32, learning rate 2e-5, trained on Kaggle GPU (Tesla T4). RoBERTa is the final model. | `Model_Result/` (models not uploaded, see below) |
| 9. Evaluation | Test-set accuracy, precision, recall, macro F1, per-label report and confusion matrix. Results are in [Results](#results) below. | `Model_Result/test_report.txt` (summarised below) |

## Labels (from Step 7, after the label fix)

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
| **Total** | **45,966** |

## The label fix

After the BERT run, the labels were checked again, because the errors were
spread across overlapping clusters rather than one bad class. Two changes
were made, and both are reported here openly:

- **Mixed News dropped (4,585 rows).** Mixed News was the weakest label
  (lowest per-cluster silhouette, about 0.0115). Before dropping it, the
  Mixed rows were re-clustered on their own (K = 2 to 5) to check whether a
  clean new category was hiding inside them. No clean sub-cluster was
  found: the silhouette scores were very low at every K (0.074, 0.064,
  0.050, 0.052), and the groups that appeared were defined by the news
  source (for example one city newspaper) or by a loose theme, not by one
  topic. So all of Mixed News was dropped.
- **Two labels merged into "Technology & Apps" (8,055 rows).** "AI Business
  Impact" (3,396 rows) and "Free Cross-Platform Apps" (4,659 rows) were
  both generic technology news with no clean boundary between them, so
  they were merged into one label.

One honest detail about the merge: the first merge script merged only
3,396 rows, because the label "Free Cross-Platform Apps" in the data file
contains a non-breaking hyphen (U+2011, written that way by the labelling
model) instead of a plain hyphen, so the exact text match missed it. The
fixed script normalises every dash-like character to a plain hyphen before
matching, and then merged all 8,055 rows. The original label file was never
changed; the fixed labels live in `Cluster_Data/cluster_data_v2.csv`.

## Split

Trainer's rule: 80% training / 20% test, and if validation is used, its 10%
comes out of the training data. So the split is **train 70% / validation 10% /
test 20%**, stratified by label (every label keeps the same share in each
split), seed 42. The split was re-run on the fixed labels
(`Cluster_Data/cluster_data_v2.csv`):

| Split | Rows |
| --- | --- |
| Train (before balancing) | 32,175 |
| Train (after balancing) | 45,664 (every label duplicated up to 5,708) |
| Validation | 4,597 |
| Test | 9,194 |

Balancing duplicated minority-label rows in the **train split only**, after the
split. Validation and test were never touched, so the evaluation stays honest.
The train count (45,664) is higher than the real train rows (32,175) because
it contains duplicated copies, not new articles.

## Results

### Model comparison

DistilBERT and BERT-base were trained on the original 10 labels
(10,111 test rows). RoBERTa was trained after the label fix, on the 8 fixed
labels (9,194 test rows), so the test sets are not identical — the comparison
is honest, but it is not a like-for-like run on the same test set.

| Model | Epochs | Max length | Test rows | Test accuracy | Precision | Recall | Macro F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DistilBERT | 3 | 128 | 10,111 | 0.8804 | 0.8766 | 0.8779 | 0.8771 |
| BERT-base | 4 | 256 | 10,111 | 0.8829 | 0.8797 | 0.8793 | 0.8794 |
| **RoBERTa** | **4** | **256** | **9,194** | **0.8999** | **0.8974** | **0.8977** | **0.8972** |

Validation accuracy per epoch, RoBERTa: 88.95%, 89.80%, **90.15%**,
89.99% (best: epoch 3). The best model (epoch 3) was saved automatically.
BERT-base: 87.26%, 87.88%, 87.92%, 88.09% (best: epoch 4). DistilBERT:
87.18%, 87.74%, 87.95% (best: epoch 3).

RoBERTa training took 44 minutes 46 seconds (2,856 steps) on a Kaggle GPU
(T4). By epoch 4 the training loss had fallen to 0.08 while the validation
loss had risen to 0.78, which means the model was memorising training rows
instead of learning anything new — the same overfitting pattern seen with
BERT, and the reason the best epoch was 3, not 4.

### Per-label F1 (RoBERTa, test set)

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

The merged "Technology & Apps" label works well (F1 0.91, against 0.85 for
AI Business Impact and 0.87 for Free Cross-Platform Apps as separate labels
under BERT), which supports the decision to merge them.

### About the 90% target

The 90% target was essentially reached, but the number needs its honest
context. Validation accuracy crossed 90% at epoch 3 (90.15%), and test
accuracy landed at 89.99% — one prediction short of 90.00% (8,274 of 9,194
correct; 8,275 would be 90.00%). However, part of the gain over BERT's
88.29% comes from the label fix itself: dropping Mixed News removed the
hardest label, and merging two overlapping labels removed a boundary the
models kept crossing. The task became easier, so the improvement is not
purely a better model. The remaining errors are still spread out rather
than fixed by one change: the biggest confusion pairs are Financial Markets
Trends predicted as Technology & Apps (69 rows), Entertainment Media as
Political Legal News (65) and Entertainment Media as Health & Disease
Research (51), out of 920 wrong predictions. Political Legal News is still
the weakest label (F1 0.85), as it was under BERT.

## Experiments (described here, not uploaded)

As the trainer directed, experiment files are **not** in this repository.
Their results are reported here instead:

- **Features:** TF-IDF 500 + PCA 50 (variance 0.276) vs embeddings 384-dim +
  PCA 50 (variance 0.497). Embeddings kept.
- **Clustering:** K-Means K = 10 (silhouette 0.0665) vs DBSCAN (10 clusters,
  21% noise on a sample). K-Means kept.
- **Labeling:** Groq LLM labels verified label by label; 2 of 10 labels
  corrected (see Step 7 above). After the first models, the labels were
  fixed again: Mixed News dropped after a sub-cluster check found no clean
  category inside it, and two labels merged into "Technology & Apps" (see
  [The label fix](#the-label-fix)).
- **Split:** first run 70/15/15, re-run to the trainer's 70/10/20 rule
  (test stays 20%, validation 10% taken from training data), then re-run
  again on the fixed labels.
- **Models:** DistilBERT 88.04% vs BERT-base 88.29% test accuracy on the
  10-label test set (10,111 rows); RoBERTa 89.99% on the 8-label test set
  (9,194 rows) after the label fix. RoBERTa is the final model.
- **Confusion:** no single dominant error pair. The most confused pairs are
  small and spread out (for example Financial Markets Trends predicted as
  Technology & Apps, 69 rows, and Entertainment Media predicted as
  Political Legal News, 65 rows), which again points to overlapping labels
  rather than one bad class.

## What is NOT in this repository (and why)

- **Full CSV data.** Only a 100-row sample of each main CSV is uploaded
  (`*_SAMPLE_100rows.csv`), as the trainer directed. The full files
  (50,551 cleaned rows; 45,966 after the label fix) are too large to review
  here and stay in the local project.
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
3. Split the data on the fixed labels:
   `py -3.14 Preprocessing\split.py --clusters Cluster_Data\cluster_data_v2.csv`
   (stratified 70/10/20, seed 42, train-only balancing).
4. Train on Kaggle (GPU T4, Internet ON) with the training notebook:
   attach the dataset with `train.csv`, `val.csv`, `test.csv` (the new
   split only — do not attach the old 10-label dataset as well, or the
   notebook may read the old files), run the cells in order. Config:
   `roberta-base`, 4 epochs, batch 32, learning rate 2e-5, max length 256.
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
