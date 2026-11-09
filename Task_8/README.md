# Task 8 — AutoML Libraries Comparison

**Status: COMPARISON COMPLETED 8 November 2026 on a 5,000-row sample.
Winner (PyCaret) re-ran on the full data on 9 November 2026:
accuracy 0.790, best model LightGBM. See below.**

## The task

Test six AutoML libraries **separately** on the same news category
task, compare their accuracy, then research **why** the best one's
accuracy is highest. Libraries: AutoGluon, lazypredict, H2O AutoML,
FLAML, PyCaret, TPOT.

## Fair-comparison method

Every library ran on the same data (`articles_enriched`, category
not null), the same TF-IDF features (title + content, 500 features),
the same stratified 80/20 split (seed 42). First round: the first
5,000 labelled rows. Reference: the earlier plain-model run scored
**0.811** (MLP and Logistic Regression tied). Note the sample is
politics-heavy (3,987 of 5,000), so its baseline is 0.798 and its
accuracies read higher than full-data numbers — expected, not a
mistake.

Each library ran in its own Python 3.12 virtual environment, because
none of the six officially supports Python 3.14 in its standard
install.

## Results (5,000-row round, test set 1,000 rows)

| Library | Accuracy | Best model | Time |
|---|---|---|---|
| **PyCaret** | **0.823** | SGDClassifier (linear SVM) | 162.2 s |
| lazypredict | 0.820 | SVC | 186.6 s |
| H2O AutoML | 0.816 | StackedEnsemble | 602.7 s |
| AutoGluon | 0.815 | LightGBMXT | 179.6 s |
| FLAML | 0.809 | LightGBM (lgbm) | 316.1 s |
| TPOT | 0.797 | Decision Tree (max_depth 2) | 857.8 s |

Baseline (always guess politics): 0.798. The chart
`automl_accuracy_comparison.png` shows the same six bars with a
dashed line at the previous best, 0.811.

## Notes on the runs

- **TPOT is the only library below the baseline.** Its 10-minute
  time cap allowed only 1 of 5 generations, and its dask workers
  never connected, so it ran single-process (`--n-jobs 1`). Its
  score is a time-capped result, not a full search.
- **H2O ran without XGBoost** ("XGBoost is not available"), and
  still reached 0.816 with a stacked ensemble. It ran on Java 25.
- **PyCaret needed one extra install** (`pip install six`) because
  its plotting helper was missing it.
- **AutoGluon's first run (0.812) was not full strength:** the plain
  install skips LightGBM, XGBoost and CatBoost. The re-run with
  those extras gave 0.815.

## Winner re-run on the full data

Only the winner, PyCaret, re-ran on all 100,085 labelled rows
(without `--limit`, TF-IDF still 500 features). Result:
**accuracy 0.790 in 4,286.2 seconds (about 71 minutes), best
model LightGBM (`LGBMClassifier`)**. That is lower than the 0.823
sample score, for two honest reasons: the full data is harder (its
baseline is 0.573, not 0.798 — the sample was politics-heavy), and
PyCaret used only 500 TF-IDF features while the earlier plain-model
run used 5,000 (best 0.811). The result file
`automl_results_pycaret.json` now holds this full-data run; the
0.823 sample score stays in the comparison table and chart above.

## Why the winner won

Research to follow once the full-data result is in.

## Files in this folder

- `automl_autogluon.py`, `automl_lazypredict.py`, `automl_h2o.py`,
  `automl_flaml.py`, `automl_pycaret.py`, `automl_tpot.py` — one
  script per library (Postgres first, `--limit` / `--max-features`
  flags, result saved to `automl_results_<library>.json`).
- `plot_automl_results.py` — draws the comparison chart.
- `AUTOML_SETUP_AND_RUN_GUIDE.md` — install and run steps.
- `automl_results_<library>.json` — one result file per library.
- `automl_accuracy_comparison.png` — the bar chart.
- `README.md` — this report.

## How to run one library (example: PyCaret)

```bash
py -3.12 -m venv env_pycaret
env_pycaret\Scripts\activate
pip install pycaret-core
pip install psycopg2-binary
python automl_pycaret.py --limit 5000
```

The scripts read Postgres (`newsdb`, password in `PGPASSWORD`) and
fall back to `news_data.csv` if the database cannot be reached.
