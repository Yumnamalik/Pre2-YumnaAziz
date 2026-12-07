# utils.py -- v1 (Data_Clean)
# Shared cleaning helpers for the PRD pipeline.
# Same cleaning rules as the earlier preprocessing work:
# clean_text() unescapes HTML, strips tags, normalizes Unicode (NFC),
# removes null bytes, and collapses all whitespace to single spaces.
# clean_url() strips surrounding whitespace only (never lowercases,
# never removes tracking parameters).

import html
import re
import unicodedata


def clean_text(text):
    """Clean one text field and return the cleaned string."""
    if text is None:
        return ""
    text = str(text)
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)  # strip HTML tags
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\x00", "")
    text = re.sub(r"\s+", " ", text)  # collapse all whitespace
    return text.strip()


def clean_url(url):
    """Strip surrounding whitespace from a URL, nothing else."""
    if url is None:
        return ""
    return str(url).strip()
