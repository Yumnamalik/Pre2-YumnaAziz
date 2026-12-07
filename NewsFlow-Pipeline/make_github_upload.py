# make_github_upload.py -- v1
# Build a clean GitHub staging copy of the PRD project.
#
# Trainer's rules:
#   1. CSV data: upload ONLY 100 rows (a sample) of each main CSV.
#   2. Experiments: do NOT upload them (no model files, no checkpoints,
#      no feature files, no logs, no predictions). Their results are
#      described in README.md instead.
#
# What this script does (it NEVER touches the original project):
#   1. Copies the whole project into a staging folder next to it.
#   2. Removes everything GitHub must not get: full CSVs, model files
#      (.safetensors/.pt/.bin/.pth), feature files (.npz/.pkl),
#      logs (.log), archives (.zip), caches and virtual environments.
#   3. Writes a 100-row sample of each main CSV into the staging copy,
#      named *_SAMPLE_100rows.csv, in the same folder as the original.
#   4. Prints a summary: what was copied, what was left out, the
#      sample row counts, and the total staging size (must stay small
#      -- GitHub rejects any single file over 100 MB).
#
# Usage (from anywhere; run with the Python that has pandas):
#   py -3.14 make_github_upload.py
#   py -3.14 make_github_upload.py --project F:\AI-ML\news_pipeline_prd
#
# Takes about 1 minute. Creates ONE new folder: <project>_github.

import argparse
import os
import shutil
import sys

import pandas as pd

# File extensions that must NEVER go to GitHub (full data, models,
# experiment outputs, caches, archives).
EXCLUDE_EXTENSIONS = {
    ".csv", ".npz", ".pt", ".safetensors", ".bin", ".pth", ".onnx",
    ".pkl", ".joblib", ".h5", ".log", ".zip", ".tar", ".gz", ".pyc",
}

# Folders that must NEVER go to GitHub.
EXCLUDE_DIRS = {
    "best_model", "checkpoint", "model_out", "__pycache__",
    ".venv", ".git", "node_modules",
}

# Main CSVs that get a 100-row sample (relative to the project root).
SAMPLE_CSVS = [
    "Processed_Data/processed_data.csv",
    "Cluster_Data/cluster_data.csv",
    "Train-Test_Data/train.csv",
    "Train-Test_Data/val.csv",
    "Train-Test_Data/test.csv",
    "Scraping/fresh_raw.csv",
]

SAMPLE_ROWS = 100


def is_excluded_dir(name):
    if name in EXCLUDE_DIRS:
        return True
    if name.startswith("checkpoint-"):
        return True
    if name.startswith("env_"):
        return True
    return False


def copy_project(src, dst):
    """Copy src to dst, skipping excluded files and folders."""
    copied = []
    skipped = []

    def ignore(dirpath, names):
        ignored = []
        for name in names:
            full = os.path.join(dirpath, name)
            if os.path.isdir(full) and is_excluded_dir(name):
                ignored.append(name)
                skipped.append(os.path.relpath(full, src) + " (folder)")
            elif os.path.isfile(full):
                _, ext = os.path.splitext(name)
                if ext.lower() in EXCLUDE_EXTENSIONS:
                    ignored.append(name)
                    skipped.append(os.path.relpath(full, src))
        return ignored

    shutil.copytree(src, dst, ignore=ignore)
    for dirpath, _, filenames in os.walk(dst):
        for name in filenames:
            copied.append(os.path.relpath(
                os.path.join(dirpath, name), dst))
    return sorted(copied), skipped


def make_samples(src, dst):
    """Write a 100-row sample of each main CSV into the staging copy."""
    made = []
    missing = []
    for rel in SAMPLE_CSVS:
        src_path = os.path.join(src, rel)
        if not os.path.exists(src_path):
            missing.append(rel)
            continue
        df = pd.read_csv(src_path, low_memory=False)
        sample = df.head(SAMPLE_ROWS)
        base, _ = os.path.splitext(os.path.basename(rel))
        out_name = base + "_SAMPLE_100rows.csv"
        out_path = os.path.join(dst, os.path.dirname(rel), out_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        sample.to_csv(out_path, index=False)
        made.append((rel, len(df), len(sample), out_name))
    return made, missing


def folder_size_bytes(path):
    total = 0
    largest = ("", 0)
    for dirpath, _, filenames in os.walk(path):
        for name in filenames:
            full = os.path.join(dirpath, name)
            size = os.path.getsize(full)
            total += size
            if size > largest[1]:
                largest = (os.path.relpath(full, path), size)
    return total, largest


def main():
    parser = argparse.ArgumentParser(
        description="Build a clean GitHub staging copy.")
    parser.add_argument(
        "--project", default=r"F:\AI-ML\news_pipeline_prd",
        help="Original PRD project folder (never modified).")
    parser.add_argument(
        "--staging", default="",
        help="Staging folder. Default: <project>_github.")
    args = parser.parse_args()

    src = os.path.abspath(args.project)
    dst = os.path.abspath(args.staging) if args.staging else src + "_github"
    if not os.path.isdir(src):
        print(f"ERROR: project folder not found: {src}")
        sys.exit(1)
    if os.path.abspath(dst) == src:
        print("ERROR: staging folder must be different from the project.")
        sys.exit(1)
    if os.path.exists(dst):
        print(f"Removing old staging folder: {dst}")
        shutil.rmtree(dst)

    print(f"Copying {src} ...")
    print("Original project is NOT touched -- only read.")
    copied, skipped = copy_project(src, dst)
    print(f"Copied {len(copied)} files.")
    print(f"Left out {len(skipped)} files/folders (data, models, "
          "experiments, caches):")
    for item in skipped:
        print(f"  - {item}")

    made, missing = make_samples(src, dst)
    print(f"\nSamples (first {SAMPLE_ROWS} rows of each main CSV):")
    for rel, total, n, out_name in made:
        print(f"  {rel}: {total} rows -> {n} rows ({out_name})")
    for rel in missing:
        print(f"  WARNING: not found, skipped: {rel}")

    total_bytes, (largest_name, largest_bytes) = folder_size_bytes(dst)
    print(f"\nStaging folder: {dst}")
    print(f"Total size: {total_bytes / (1024 * 1024):.2f} MB")
    print(f"Largest file: {largest_name} "
          f"({largest_bytes / (1024 * 1024):.2f} MB)")
    if largest_bytes >= 100 * 1024 * 1024:
        print("WARNING: a file is 100 MB or bigger -- GitHub will "
              "reject it. Remove it before uploading.")
    else:
        print("All files are under the 100 MB GitHub limit. Ready to "
              "upload this staging folder.")
    print("Done.")


if __name__ == "__main__":
    main()
