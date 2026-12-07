# summarizer.py -- v1 (Preprocessing)
# PRD Step 3: Article Summarization (extractive).
# Input : Clean_Data/clean_data.csv
# Output: Processed_Data/processed_data.csv (same rows + summary column)
#         Preprocessing/summary.json (counts + method)
#
# METHOD -- EXTRACTIVE, no LLM API.
# News writing puts the key facts first (inverted pyramid), so the
# summary is the first 3 sentences of the cleaned content (never more
# than 5 sentences, per the PRD). Nothing is invented: every summary
# sentence comes word-for-word from the article itself.
#
# Why not LLM summaries for all 50,000 articles? The available free
# LLM tier (Groq, ~200,000 tokens/day) would need months for 50,000
# articles. The LLM API is used where it matters and fits: cluster
# labeling in PRD Step 7 (~200 calls). This is stated openly in the
# project report.
#
# Usage (from the project root, in env_pycaret):
#   python Preprocessing\summarizer.py

import json
import os
import re

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text):
    """Split text into sentences on . ! ? followed by whitespace."""
    if text is None or not isinstance(text, str):
        return []  # NaN / missing content -> no sentences
    text = text.strip()
    if not text:
        return []
    parts = [s.strip() for s in SENTENCE_SPLIT.split(text)]
    return [s for s in parts if s]


def summarize_text(text, max_sentences=3, max_chars=600):
    """Extractive summary: first sentences of the text, capped.

    Returns "" only if the text has no usable sentence.
    """
    sentences = split_sentences(text)
    if not sentences:
        return ""
    picked = sentences[:max_sentences]
    summary = " ".join(picked)
    if len(summary) > max_chars:
        # Cut at the last full sentence that fits, else hard-cut.
        cut = summary[:max_chars]
        last_end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        summary = cut[:last_end + 1] if last_end > 0 else cut.strip()
    return summary


def main():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    in_csv = cfg["input_csv"]
    out_csv = cfg["output_csv"]
    out_json = cfg["summary_json"]
    max_sentences = cfg.get("max_summary_sentences", 3)
    max_chars = cfg.get("max_summary_chars", 600)

    print(f"Loading {in_csv} ...")
    df = pd.read_csv(in_csv)
    total = len(df)
    print(f"Loaded {total} rows.")

    df["summary"] = df["content_clean"].apply(
        lambda t: summarize_text(t, max_sentences, max_chars)
    )
    failed = int((df["summary"] == "").sum())
    done = total - failed
    print(f"Summaries written: {done}; failed (empty): {failed}.")

    sent_counts = df["summary"].apply(
        lambda s: len(split_sentences(s)) if s else 0
    )
    word_counts = df["summary"].apply(
        lambda s: len(str(s).split()) if s else 0
    )
    print(f"Average summary: {sent_counts.mean():.2f} sentences, "
          f"{word_counts.mean():.1f} words.")

    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    df.to_csv(out_csv, index=False)
    print(f"Saved {out_csv}: {len(df)} rows.")

    summary = {
        "method": "extractive summarization (first sentences of the "
                  "cleaned content; no LLM API call)",
        "why_not_llm": "The free LLM tier (~200,000 tokens/day) cannot "
                       "summarize 50,000 articles within the project "
                       "week. The LLM API is used for cluster labeling "
                       "(Step 7), where only ~200 calls are needed.",
        "provider": "none (extractive, offline)",
        "articles_received": int(total),
        "summaries_generated": int(done),
        "summaries_failed": int(failed),
        "max_summary_sentences": max_sentences,
        "max_summary_chars": max_chars,
        "avg_summary_sentences": round(float(sent_counts.mean()), 2),
        "avg_summary_words": round(float(word_counts.mean()), 1),
        "max_sentences_observed": int(sent_counts.max()),
        "configuration": cfg,
    }
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_json}.")
    print("Done.")


if __name__ == "__main__":
    main()
