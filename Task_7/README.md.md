# Model Training and Accuracy — News Article Category Prediction

## Task

Train machine learning models on the scraped news data and check the
accuracy of each model. Models: linear regression, logistic
regression, decision tree, random forest, KNN, SVM, and a small
neural network (for the activation function).

## Data

- Source: `articles_enriched` in Postgres (fixed, cleaned and
  enriched news data).
- Labelled rows used: **99,985** of 100,085 enriched rows. 100 rows
  (0.1%) still have no category and were not used for training.
- Target (label): `category` — 5 classes.

| Category | Rows |
|---|---:|
| politics | 57,223 |
| Technology | 18,161 |
| health | 11,954 |
| Market/Stock | 9,585 |
| energy | 3,062 |

- Features: TF-IDF of title + content (5,000 features, unigrams and
  bigrams, sublinear TF). The vectorizer was fitted on the training
  data only, so no test information leaked into training.
- Split: 80% training (79,988 rows), 20% test (19,997 rows),
  stratified by category, random seed 42.

## Results — test accuracy

| Model | Test accuracy |
|---|---:|
| Neural Network (MLP, relu) | 0.811 |
| Logistic Regression | 0.811 |
| SVM (LinearSVC) | 0.809 |
| Random Forest | 0.803 |
| KNN (k=5, cosine) | 0.794 |
| Decision Tree | 0.741 |
| Baseline (always guess politics) | 0.572 |

Best model: Neural Network (MLP, relu) and Logistic Regression,
tied at 0.811. Every classifier beat the baseline (0.572) by 17 to
24 percentage points.

## Best model in detail (Neural Network)

| Category | Precision | Recall | F1-score | Test rows |
|---|---:|---:|---:|---:|
| Market/Stock | 0.715 | 0.558 | 0.627 | 1,917 |
| Technology | 0.802 | 0.771 | 0.786 | 3,632 |
| energy | 0.641 | 0.469 | 0.542 | 612 |
| health | 0.809 | 0.571 | 0.670 | 2,391 |
| politics | 0.831 | 0.935 | 0.880 | 11,445 |

Macro-average F1: 0.701. Weighted-average F1: 0.803.

## Linear regression (a number, not a category)

Linear regression predicted content length (words) from title
length. R-squared: **0.036**, mean absolute error: 339.3 words.
Accuracy does not apply here, because this model predicts a number.
Result: title length does not predict content length.

## Activation function

The neural network uses ReLU in its hidden layer. A short demo in
the script shows sigmoid (the same S-curve logistic regression
uses) and ReLU on the same inputs: sigmoid squeezes any number
into 0..1, ReLU turns negatives into 0 and keeps positives.

## Findings

1. The two best models (neural network and logistic regression)
   reach 81.1% test accuracy on 5 categories.
2. Decision tree is the weakest classifier (74.1%), but still well
   above the 57.2% baseline.
3. The model recognises politics best (recall 0.935) and the
   smallest classes worst (energy recall 0.469, Market/Stock
   0.558). This is class imbalance: politics has 57,223 examples,
   energy only 3,062.
4. Title length is not a useful predictor of content length
   (R-squared 0.036).

## Reproducibility

- Script: `train_models.py` (Version 2026-11-07 v1; v2 changes
  only the data-loading call and gives identical results).
- Full output saved to `model_results.txt`.
- Run time: about 11 minutes for the full run.
