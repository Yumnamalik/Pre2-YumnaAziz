# main.py -- v1 (Preprocessing)
# Entry point for the Preprocessing stage (PRD Steps 3-5).
# Step 3 (this run): extractive summarization via summarizer.py.
# Steps 5 (features) and the train/test split come next as separate
# scripts in this folder.
#
# Usage (from the project root, in env_pycaret):
#   python Preprocessing\main.py

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from summarizer import main as summarize_main  # noqa: E402

if __name__ == "__main__":
    summarize_main()
