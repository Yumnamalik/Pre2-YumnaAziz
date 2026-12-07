# label_cluster.py -- v1 (Clustering)
# PRD Step 7: Cluster Labeling.
# Input : Cluster_Data/cluster_data.csv (id, cluster -- from
#         cluster.py, Step 6) and Processed_Data/processed_data.csv
#         (id, title_clean, summary -- from summarizer.py, Step 3).
#         Cluster_Data/summary.json is read for the top-words table
#         (extra context for the prompt), never overwritten blindly.
# Output: Cluster_Data/cluster_labels.json (one entry per cluster:
#         label, one-line description, size, sample ids, top words)
#         Cluster_Data/cluster_data.csv (label column ADDED, same rows)
#         Cluster_Data/summary.json (a "labels" section is added;
#         the K table and top words stay as they were).
#
# METHOD: for each cluster, 10 sample articles (random, seed 42 --
# title + summary) are sent to Groq (model openai/gpt-oss-20b) with a
# prompt asking for a short human-readable label (2-4 words) and one
# line saying what the cluster is about. The model sees only the
# samples; it never invents articles. Labels are a DRAFT for manual
# review (the PRD requires it) -- read cluster_labels.json, fix any
# label that looks wrong, then run split.py.
#
# API KEY: read from the GROQ_API_KEY environment variable ONLY.
# Never put a key in this file or in any submitted file. The key
# Yumna used for the category task was exposed in a screenshot, so
# she needs a FRESH key before this step (make a new one, revoke
# the old one). One call per cluster (~10-12 calls total), so the
# free-tier daily limit is not a problem.
#
# SAFETY: a 429 (rate limit) or 401 (bad key) stops the run at once
# and saves the labels done so far, so nothing is lost and no key
# limit is wasted. --dry-run tests the whole flow without calling
# the API at all (labels say "DRY-RUN").
#
# Usage (from the project root, in env_pycaret -- no special
# packages needed, only requests + pandas):
#   $env:GROQ_API_KEY="gsk_..."        (new terminal: set it again)
#   python Clustering\label_cluster.py --dry-run   (test, no API)
#   python Clustering\label_cluster.py              (real run)

import argparse
import json
import os
import sys

import pandas as pd
import requests

DEFAULT_CLUSTERS = "Cluster_Data/cluster_data.csv"
DEFAULT_CSV = "Processed_Data/processed_data.csv"
DEFAULT_SUMMARY = "Cluster_Data/summary.json"
DEFAULT_LABELS = "Cluster_Data/cluster_labels.json"

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-20b"
SAMPLES_PER_CLUSTER = 10


def groq_label(samples, top_words, api_key):
    """Ask Groq for one label + one line for a cluster.

    Returns (label, about) or raises RuntimeError("STOP_429") /
    RuntimeError("STOP_401") when the run must stop at once.
    """
    lines = []
    for i, (_, row) in enumerate(samples.iterrows(), start=1):
        title = str(row["title_clean"]) if pd.notna(row["title_clean"]) \
            else ""
        summary = str(row["summary"]) if pd.notna(row["summary"]) \
            else ""
        lines.append(f"{i}. Title: {title}\n   Summary: {summary}")
    prompt = (
        "These are sample news articles from ONE topic cluster. "
        "Give the cluster a short human-readable label (2-4 words) "
        "and one line saying what it is about.\n"
        "Most distinctive words in this cluster: "
        + ", ".join(top_words)
        + "\n\nArticles:\n"
        + "\n".join(lines)
        + "\n\nReply in exactly this format, nothing else:\n"
        "Label: <2-4 words>\n"
        "About: <one short line>"
    )
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "NewsClusterLabeler/1.0",
    }
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "max_tokens": 300,
    }
    try:
        resp = requests.post(GROQ_URL, headers=headers,
                             json=body, timeout=60)
    except Exception as exc:
        raise RuntimeError(f"REQUEST_FAILED: {exc}")
    if resp.status_code == 429:
        raise RuntimeError("STOP_429")
    if resp.status_code == 401:
        raise RuntimeError("STOP_401")
    if resp.status_code != 200:
        raise RuntimeError(f"API_ERROR_{resp.status_code}: "
                           f"{resp.text[:200]}")
    text = resp.json()["choices"][0]["message"]["content"].strip()
    label, about = "", ""
    for line in text.splitlines():
        line = line.strip()
        if line.lower().startswith("label:"):
            label = line.split(":", 1)[1].strip()
        elif line.lower().startswith("about:"):
            about = line.split(":", 1)[1].strip()
    if not label:
        # The model did not follow the format: keep its raw first
        # line as the label and flag it for manual review.
        label = text.splitlines()[0].strip()[:60] if text else ""
        about = "NEEDS MANUAL REVIEW (model did not follow format)"
    return label, about


def save_checkpoint(labels, labels_path, clusters_df, out_csv,
                    summary_path):
    """Save whatever labels exist so far (also used on a stop)."""
    with open(labels_path, "w", encoding="utf-8") as f:
        json.dump(labels, f, indent=2, ensure_ascii=False)
    label_map = {entry["cluster"]: entry["label"] for entry in labels}
    out = clusters_df.copy()
    out["label"] = out["cluster"].map(label_map)
    out.to_csv(out_csv, index=False)
    if os.path.exists(summary_path):
        with open(summary_path, encoding="utf-8") as f:
            summary = json.load(f)
    else:
        summary = {}
    summary["labels"] = labels
    summary["labels_note"] = (
        "Draft labels from Groq (one call per cluster) for manual "
        "review. Fix any label in cluster_labels.json, then re-run "
        "split.py -- the label column in cluster_data.csv is what "
        "training uses.")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(
        description="Label clusters with Groq (PRD Step 7).")
    parser.add_argument("--clusters", default=DEFAULT_CLUSTERS)
    parser.add_argument("--csv", default=DEFAULT_CSV)
    parser.add_argument("--summary", default=DEFAULT_SUMMARY)
    parser.add_argument("--labels-out", default=DEFAULT_LABELS)
    parser.add_argument("--samples", type=int,
                        default=SAMPLES_PER_CLUSTER)
    parser.add_argument("--dry-run", action="store_true",
                        help="No API call; placeholder labels only.")
    args = parser.parse_args()

    api_key = os.environ.get("GROQ_API_KEY", "")
    if not args.dry_run and not api_key:
        print("ERROR: GROQ_API_KEY is not set. Set it first "
              "(fresh key -- the old one was exposed), e.g.:")
        print('  $env:GROQ_API_KEY="gsk_..."')
        print("Or run with --dry-run to test without the API.")
        sys.exit(1)

    print(f"Loading {args.clusters} ...")
    clusters = pd.read_csv(args.clusters)
    print(f"Loading {args.csv} ...")
    df = pd.read_csv(args.csv, usecols=[
        "id", "title_clean", "summary"])
    merged = clusters.merge(df, on="id", how="left")
    print(f"Clusters: {sorted(clusters['cluster'].unique())} "
          f"({clusters['cluster'].nunique()} clusters, "
          f"{len(clusters)} rows).")

    top_words = {}
    if os.path.exists(args.summary):
        with open(args.summary, encoding="utf-8") as f:
            top_words = json.load(f).get(
                "top_words_per_cluster", {})

    labels = []
    # RESUME: if a previous run saved labels (e.g. it stopped on a
    # rate limit), keep them and only label the missing clusters --
    # never pay for the same cluster twice.
    if os.path.exists(args.labels_out):
        with open(args.labels_out, encoding="utf-8") as f:
            labels = json.load(f)
        done = {entry["cluster"] for entry in labels}
        print(f"Resuming: {len(labels)} cluster(s) already labelled "
              f"({sorted(done)}).")
    else:
        done = set()
    for c in sorted(clusters["cluster"].unique()):
        if int(c) in done:
            continue
        sub = merged[merged["cluster"] == c]
        n = len(sub)
        sample = sub.sample(n=min(args.samples, n),
                            random_state=42)
        words = top_words.get(f"cluster_{c}", [])
        if args.dry_run:
            label, about = (f"Cluster {c} (DRY-RUN)",
                            "Dry-run placeholder, no API call.")
        else:
            print(f"Cluster {c} ({n} rows): asking Groq ...")
            try:
                label, about = groq_label(sample, words, api_key)
            except RuntimeError as exc:
                msg = str(exc)
                if msg == "STOP_429":
                    print("STOPPED: Groq rate limit (429). Labels "
                          "done so far are saved. Wait for the "
                          "daily reset (5:00 AM PKT) and run again "
                          "-- it resumes from the saved file.")
                elif msg == "STOP_401":
                    print("STOPPED: bad API key (401). Check the "
                          "key, set GROQ_API_KEY again, and run "
                          "again.")
                else:
                    print(f"STOPPED: {msg}. Labels done so far "
                          "are saved.")
                save_checkpoint(labels, args.labels_out, clusters,
                                args.clusters, args.summary)
                sys.exit(1)
        print(f"  cluster {c}: {label} -- {about}")
        labels.append({
            "cluster": int(c),
            "label": label,
            "about": about,
            "n_articles": int(n),
            "sample_ids": [int(i) for i in sample["id"]],
            "top_words": words,
        })

    save_checkpoint(labels, args.labels_out, clusters,
                    args.clusters, args.summary)
    print(f"\nSaved {args.labels_out} and updated "
          f"{args.clusters} (label column added).")
    print("Labels (DRAFT -- review them before training):")
    for entry in labels:
        print(f"  cluster {entry['cluster']} "
              f"({entry['n_articles']} rows): {entry['label']}")
    print("Done.")


if __name__ == "__main__":
    main()
