# cluster.py -- v2 (Clustering)
# PRD Step 6: Clustering.
# Input : Processed_Data/features.npz (X = 50 PCA dims, ids -- from
#         features.py, Step 5) and Processed_Data/processed_data.csv
#         (only for the top-words-per-cluster table).
# Output: Cluster_Data/cluster_data.csv (id, cluster)
#         Cluster_Data/summary.json (K table, chosen K, sizes, DBSCAN
#         comparison, top words per cluster)
#
# METHOD (same tools Yumna already knows from the PCA task):
#   1. Centroid-based: K-Means, K from 8 to 12 (a larger K on purpose,
#      so small topics such as energy get their own cluster instead
#      of being swallowed by politics). Each K is scored with
#      silhouette (on a 5,000-row sample, so it stays fast) and
#      Davies-Bouldin (lower is better). Best K = highest silhouette.
#   2. Density-based: DBSCAN on a 5,000-row random sample, min_samples
#      5, with eps picked from the data itself (the 25th / 50th /
#      75th percentile of the 5th-nearest-neighbour distance -- the
#      classic k-distance rule). Reports how many clusters it finds
#      and how much it calls noise. DBSCAN is a COMPARISON only -- the
#      final labels come from K-Means, because DBSCAN on 50,000 rows
#      in 50 dimensions is slow and its noise points would still need
#      a label.
#   3. Manual inspection aid: top 10 TF-IDF words per cluster, from
#      title + summary (same text as features.py).
#
# No category column is used anywhere: clustering is unsupervised,
# exactly as in the PCA task. The clusters get their names later,
# in Step 7 (labeling).
#
# Usage (from the project root, with py -3.14 -- sklearn is blocked
# in the 3.12 venvs by Application Control, but works in 3.14):
#   py -3.14 Clustering\cluster.py
#   py -3.14 Clustering\cluster.py --limit 5000   (quick test)

import argparse
import json
import os

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.neighbors import NearestNeighbors

DEFAULT_NPZ = "Processed_Data/features.npz"
DEFAULT_CSV = "Processed_Data/processed_data.csv"
DEFAULT_OUT_DIR = "Cluster_Data"

K_MIN = 8
K_MAX = 12
SILHOUETTE_SAMPLE = 5000
DBSCAN_SAMPLE = 5000
DBSCAN_MIN_SAMPLES = 5
TOP_WORDS = 10


def build_text(row):
    """Title + summary; same rule as features.py."""
    title = str(row["title_clean"]) if pd.notna(row["title_clean"]) \
        else ""
    summary = str(row["summary"]) if pd.notna(row["summary"]) else ""
    if not summary.strip():
        content = str(row["content_clean"]) \
            if pd.notna(row["content_clean"]) else ""
        summary = content[:600]
    return (title + " " + summary).strip()


def main():
    parser = argparse.ArgumentParser(
        description="Clustering: K-Means K search + DBSCAN comparison."
    )
    parser.add_argument("--npz", default=DEFAULT_NPZ,
                        help="Input features file.")
    parser.add_argument("--csv", default=DEFAULT_CSV,
                        help="Input CSV for top-words table.")
    parser.add_argument("--k-min", type=int, default=K_MIN)
    parser.add_argument("--k-max", type=int, default=K_MAX)
    parser.add_argument("--limit", type=int, default=0,
                        help="Optional row limit for testing.")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    print(f"Loading {args.npz} ...")
    data = np.load(args.npz)
    X = data["X"].astype(np.float64)
    ids = data["ids"]
    if args.limit:
        X = X[:args.limit]
        ids = ids[:args.limit]
    print(f"Loaded {X.shape[0]} rows x {X.shape[1]} dims.")
    rng = np.random.RandomState(42)

    # --- 1. K-Means, K search ----------------------------------------
    print(f"K-Means search, K = {args.k_min}..{args.k_max} ...")
    k_table = []
    best = None
    labels_by_k = {}
    for k in range(args.k_min, args.k_max + 1):
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = km.fit_predict(X)
        sil = float(silhouette_score(X, labels,
                                     sample_size=min(
                                         SILHOUETTE_SAMPLE, len(X)),
                                     random_state=42))
        db = float(davies_bouldin_score(X, labels))
        sizes = [int((labels == c).sum()) for c in range(k)]
        row = {"k": k, "silhouette": round(sil, 4),
               "davies_bouldin": round(db, 4),
               "smallest_cluster": min(sizes),
               "largest_cluster": max(sizes),
               "cluster_sizes": sizes}
        k_table.append(row)
        labels_by_k[k] = labels
        print(f"  K={k}: silhouette {sil:.4f}, "
              f"Davies-Bouldin {db:.4f}, "
              f"sizes {min(sizes)}..{max(sizes)}")
    best_row = max(k_table, key=lambda r: r["silhouette"])
    best_k = best_row["k"]
    print(f"Chosen K = {best_k} (highest silhouette "
          f"{best_row['silhouette']:.4f}).")
    labels = labels_by_k[best_k]

    # --- 2. DBSCAN comparison (on a sample) --------------------------
    # eps is picked FROM the data: the distance to the 5th nearest
    # neighbour (the classic k-distance rule). Fixed eps values would
    # be a guess, and in 50 dimensions a wrong guess finds either
    # everything or nothing.
    print(f"DBSCAN comparison on a {DBSCAN_SAMPLE}-row sample ...")
    sample_idx = rng.choice(len(X),
                            size=min(DBSCAN_SAMPLE, len(X)),
                            replace=False)
    X_sample = X[sample_idx]
    nn = NearestNeighbors(
        n_neighbors=DBSCAN_MIN_SAMPLES + 1).fit(X_sample)
    dists, _ = nn.kneighbors(X_sample)
    kth = dists[:, DBSCAN_MIN_SAMPLES]
    eps_grid = sorted(set(round(float(q), 3) for q in np.quantile(
        kth, [0.25, 0.5, 0.75])))
    print(f"  5th-neighbour distance: 25% {eps_grid[0]}, "
          f"median {eps_grid[1] if len(eps_grid) > 1 else eps_grid[0]}, "
          f"75% {eps_grid[-1]} -- using these as eps.")
    dbscan_table = []
    for eps in eps_grid:
        db_labels = DBSCAN(eps=eps,
                           min_samples=DBSCAN_MIN_SAMPLES).fit_predict(
                               X_sample)
        n_noise = int((db_labels == -1).sum())
        n_clusters = len(set(db_labels)) - (1 if -1 in db_labels else 0)
        dbscan_table.append({
            "eps": eps,
            "min_samples": DBSCAN_MIN_SAMPLES,
            "clusters_found": int(n_clusters),
            "noise_rows": n_noise,
            "noise_pct": round(100.0 * n_noise / len(X_sample), 1),
        })
        print(f"  eps={eps}: {n_clusters} clusters, "
              f"noise {n_noise}/{len(X_sample)} "
              f"({100.0 * n_noise / len(X_sample):.1f}%)")

    # --- 3. Top words per cluster (manual inspection aid) ------------
    print("Top words per cluster ...")
    top_words = {}
    try:
        df = pd.read_csv(args.csv, usecols=[
            "id", "title_clean", "content_clean", "summary"])
        if args.limit:
            df = df.head(args.limit).copy()
        # Positional alignment (v2): the CSV rows are in the SAME
        # order as features.npz (features.py reads the CSV in
        # order), so NO id join is needed. An id join is WRONG
        # here: if two rows share an id, .loc duplicates rows
        # (seen 2026-11-28: 35 top-up rows shared ids, the table
        # grew 50,551 -> 50,621 and was skipped). The id column
        # itself is only carried along, never joined on.
        if len(df) != len(ids):
            raise ValueError(
                f"row count mismatch: CSV has {len(df)} rows but "
                f"features.npz has {len(ids)} rows")
        if len(set(ids.tolist())) != len(ids):
            print("  WARNING: duplicate ids in features.npz "
                  "(two top-up files shared one id range) -- fix "
                  "the source CSVs and re-run selection; the top "
                  "words below are positional and still correct.")
        df = df.reset_index(drop=True)
        df["text"] = df.apply(build_text, axis=1)
        vec = TfidfVectorizer(max_features=500, ngram_range=(1, 2),
                              min_df=2, sublinear_tf=True,
                              stop_words="english")
        X_tfidf = vec.fit_transform(df["text"])
        terms = np.array(vec.get_feature_names_out())
        overall_mean = np.asarray(
            X_tfidf.mean(axis=0)).ravel()
        for c in range(best_k):
            mask = labels == c
            if mask.sum() == 0:
                top_words[f"cluster_{c}"] = []
                continue
            mean_tfidf = np.asarray(
                X_tfidf[mask].mean(axis=0)).ravel()
            # Distinctiveness: how much MORE this cluster uses a
            # word than the whole data does. Plain means would put
            # the same generic words on top of every cluster.
            score = mean_tfidf - overall_mean
            top_idx = score.argsort()[::-1][:TOP_WORDS]
            top_words[f"cluster_{c}"] = [
                terms[i] for i in top_idx]
            print(f"  cluster {c} ({int(mask.sum())} rows): "
                  f"{', '.join(top_words[f'cluster_{c}'][:5])} ...")
    except Exception as exc:
        print(f"  top-words table skipped ({exc})")
        top_words = {}

    # --- Save ---------------------------------------------------------
    os.makedirs(args.out_dir, exist_ok=True)
    out_csv = os.path.join(args.out_dir, "cluster_data.csv")
    pd.DataFrame({"id": ids, "cluster": labels}).to_csv(
        out_csv, index=False)
    print(f"Saved {out_csv}: {len(ids)} rows.")

    summary = {
        "method": "K-Means (centroid) K search 8..12 + DBSCAN "
                  "(density) comparison on a 5,000-row sample",
        "input_rows": int(len(ids)),
        "feature_dims": int(X.shape[1]),
        "k_search": k_table,
        "chosen_k": int(best_k),
        "chosen_silhouette": best_row["silhouette"],
        "chosen_davies_bouldin": best_row["davies_bouldin"],
        "cluster_sizes": best_row["cluster_sizes"],
        "dbscan_comparison": dbscan_table,
        "dbscan_note": "DBSCAN is a comparison only; final labels "
                       "are K-Means, because DBSCAN noise points "
                       "would still need a label.",
        "top_words_per_cluster": top_words,
        "output_files": [out_csv,
                         os.path.join(args.out_dir, "summary.json")],
    }
    out_json = os.path.join(args.out_dir, "summary.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_json}.")
    print("Done.")


if __name__ == "__main__":
    main()
