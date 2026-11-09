"""Version: 2026-10-30 v10
v10 changes: the parser now tolerates a redundant category number in
the model's reply, e.g. "1. 5. politics" (headline number + category
number 5 + name) is read as politics. Previously such lines were all
rejected, so a whole batch parsed 0 lines. A batch in which every row
gets the same category now also prints a NOTE, so a model stuck on
one answer can be spot-checked instead of trusted blindly.

Assign one category to every article in articles_enriched using the
Groq API (free tier) with prompt engineering.

Method (same prompt design as planned for Grok, only the provider changed,
because a free Grok API key requires a payment method):
  - Titles are sent in batches (default 50 per request).
  - The model must reply with exactly one line per title:
    "<number>. <category>" using ONLY the 5 trainer categories.
  - Every reply line is validated. A title whose category is missing or
    invalid is retried on its own once. If it still fails, it is left
    NULL and reported at the end. A category is NEVER guessed by this
    script.

Resume safety (checkpoint = the database itself):
  - Only rows with category IS NULL are processed.
  - Every batch is committed immediately.
  - If the run stops (rate limit, closed laptop, new key), run the same
    command again and it continues with the remaining rows only.

Rate limits (free tier):
  - On HTTP 429 the script waits and retries a few times with growing
    waits. If a key's daily limit is reached and GROQ_API_KEYS holds
    more keys, it switches to the next key automatically and keeps
    going. If every key is exhausted, it stops cleanly with a message
    and all progress stays saved. Run it again the next day, or with
    new keys, to continue.

Usage (from the project folder, with PGPASSWORD and a Groq key set):
  python categorize_groq.py --limit 50    (test: one batch only)
  python categorize_groq.py               (full run: all remaining rows)
  python categorize_groq.py --batch-size 100 --delay 25
  (Keys: $env:GROQ_API_KEY="gsk_...." for one key, or
   $env:GROQ_API_KEYS="gsk_...1,gsk_...2" for rotation.)
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import psycopg2

DEFAULT_MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"

CATEGORIES = ["Market/Stock", "Technology", "health", "energy", "politics"]
CANONICAL = {name.lower(): name for name in CATEGORIES}

SYSTEM_PROMPT = """You are a news article classifier. Classify each news headline into exactly one of the following 5 categories:
1. Market/Stock
2. Technology
3. health
4. energy
5. politics

Category meanings:
- Market/Stock: stock markets, shares, company earnings, business, finance, economy, trade, prices, banks.
- Technology: computers, software, AI, internet, phones, gadgets, apps, tech companies and their products.
- health: diseases, medicine, hospitals, doctors, fitness, mental health, medical research, public health.
- energy: oil, gas, electricity, solar, wind, coal, fuel, power plants, energy prices and policy.
- politics: governments, elections, politicians, parties, laws, parliament, diplomacy, wars and conflicts between states.

Rules:
- Headlines may be in any language; classify by meaning.
- Output ONLY one line per headline, in this exact format: <number>. <category>
- Use ONLY the 5 category names above, exactly as written. Do not invent new categories and do not write "Other".
- If a headline fits more than one category, choose the single closest one.
- Do not add explanations, apologies, or extra text."""

LINE_RE = re.compile(r"^\s*(?:(\d+)\s*[.)\:\-]\s*)?(.+?)\s*$")


def normalize_category(name):
    """Map a model-written category to the canonical trainer spelling.

    Tolerates case, trailing periods, and spaces around the slash, so
    'Market / Stock.' and 'TECHNOLOGY' still map correctly. Anything
    else returns None (never guessed).
    """
    text = name.strip().lower().strip(" .\"'*")
    text = re.sub(r"\s*/\s*", "/", text)
    text = re.sub(r"\s+", " ", text)
    return CANONICAL.get(text)


def clean_title(title):
    """Make a title safe for a numbered list: one line, bounded length."""
    if title is None:
        return ""
    text = " ".join(str(title).split())
    return text[:300]


def _call_groq_once(api_key, model, titles):
    """Send one batch of titles, handling HTTP 429 retries.

    Returns (content, usage, finish_reason, reasoning_content).
    Raises RuntimeError("LIMIT_REACHED") when the daily limit is hit,
    so the caller can stop cleanly with progress saved.
    """
    numbered = "\n".join(
        "%d. %s" % (i + 1, title) for i, title in enumerate(titles)
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": (
                "Classify the following headlines. Reply with one line "
                "per headline, numbered the same way.\n\n" + numbered
            )},
        ],
        # The cap must cover reasoning AND the answer: gpt-oss reasons
        # before answering, and if reasoning eats the whole cap the
        # visible content comes back empty.
        "max_tokens": max(2000, len(titles) * 40),
        "temperature": 0,
        # gpt-oss thinks (reasoning tokens) before answering. Low effort is
        # enough for simple classification and keeps the free token budget
        # from being eaten by reasoning. Remove this line if the API ever
        # rejects it for another model.
        "reasoning_effort": "low",
    }
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
            # v2 fix: urllib's default User-Agent is blocked by Cloudflare
            # (error 1010) before the request reaches Groq. A descriptive
            # User-Agent is required.
            "User-Agent": "NewsCategoryClassifier/1.0",
        },
        method="POST",
    )
    waits = [10, 20, 40, 80, 160]
    for attempt, wait in enumerate(waits):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = json.loads(response.read().decode("utf-8"))
            message = body["choices"][0]["message"]
            return (
                message.get("content") or "",
                body.get("usage"),
                body["choices"][0].get("finish_reason"),
                message.get("reasoning_content"),
            )
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            if exc.code == 401:
                # A wrong key never becomes right by retrying.
                raise RuntimeError("INVALID_KEY")
            if exc.code == 429 and attempt < len(waits) - 1:
                print("Rate limit (429). Retry", attempt + 1, "- waiting", wait, "seconds.")
                time.sleep(wait)
                continue
            if exc.code == 429:
                raise RuntimeError("LIMIT_REACHED")
            raise RuntimeError("HTTP %s: %s" % (exc.code, detail))
    raise RuntimeError("LIMIT_REACHED")


def call_groq(api_key, model, titles):
    """Send one batch, retrying transient network errors.

    A dropped connection (e.g. WinError 10054, reset by the remote
    host during the SSL handshake) is a network blip, not an API
    refusal: retry it a few times with growing waits. If the network
    stays down, raise RuntimeError("NETWORK_FAILED...") so the caller
    stops cleanly with progress saved instead of crashing.
    """
    network_waits = [10, 30, 60]
    for net_attempt, net_wait in enumerate(network_waits):
        try:
            return _call_groq_once(api_key, model, titles)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if net_attempt < len(network_waits) - 1:
                print("Network error (%s). Retrying in %s seconds."
                      % (getattr(exc, "reason", exc), net_wait))
                time.sleep(net_wait)
                continue
            raise RuntimeError("NETWORK_FAILED: %s" % getattr(exc, "reason", exc))


def normalize_category_text(text):
    """Map reply text to a canonical category, tolerating a redundant
    category number: the model sometimes writes "5. politics" (the
    category's number from the prompt plus its name). The number is
    stripped ONLY when the remainder is a valid category, so nothing
    is ever guessed.
    """
    category = normalize_category(text)
    if category is not None:
        return category
    numbered = re.match(r"^\s*\d+\s*[.)\:\-]\s*(.+?)\s*$", text)
    if numbered:
        return normalize_category(numbered.group(1))
    return None


def parse_reply(reply, count):
    """Return {position: category} for valid lines only (1-based positions).

    Numbered lines win by their number. If NO line has a number, an
    unnumbered list is accepted only when its length matches the batch
    exactly (order = position). Mixed or partial output leaves the rest
    for retry; nothing is ever guessed.
    """
    numbered = {}
    unnumbered = []
    for line in reply.strip().splitlines():
        match = LINE_RE.match(line)
        if not match:
            continue
        category = normalize_category_text(match.group(2))
        if category is None:
            continue
        if match.group(1) is not None:
            position = int(match.group(1))
            if 1 <= position <= count:
                numbered[position] = category
        else:
            unnumbered.append(category)
    if numbered:
        return numbered
    if len(unnumbered) == count:
        return {i + 1: category for i, category in enumerate(unnumbered)}
    return {}


def main():
    parser = argparse.ArgumentParser(description="Categorize articles with Groq.")
    parser.add_argument("--limit", type=int, default=None,
                        help="Test mode: categorize only the first N remaining rows.")
    parser.add_argument("--batch-size", type=int, default=50,
                        help="Titles per API request (default: 50).")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help="Groq model id (default: %(default)s).")
    parser.add_argument("--delay", type=float, default=12.0,
                        help="Seconds to wait between requests (default: 12).")
    parser.add_argument("--debug", action="store_true",
                        help="Print every batch's raw reply (first 800 chars).")
    args = parser.parse_args()

    if not os.environ.get("PGPASSWORD"):
        print("ERROR: PGPASSWORD is not set in this terminal window.")
        sys.exit(1)
    # One key, or several comma-separated keys for automatic rotation:
    # when a key hits its daily limit the script switches to the next
    # one instead of stopping, so an overnight run keeps going.
    keys_raw = os.environ.get("GROQ_API_KEYS") or os.environ.get("GROQ_API_KEY") or ""
    api_keys = [key.strip() for key in keys_raw.split(",") if key.strip()]
    if not api_keys:
        print("ERROR: no Groq key is set in this terminal window.")
        print("Set one key with: $env:GROQ_API_KEY=\"gsk_....\"")
        print("Or several keys with: $env:GROQ_API_KEYS=\"gsk_...1,gsk_...2\"")
        sys.exit(1)
    api_key = api_keys[0]
    key_index = 0
    if len(api_keys) > 1:
        print("Key rotation enabled:", len(api_keys), "keys.")

    conn = psycopg2.connect(
        host=os.environ.get("PGHOST", "localhost"),
        port=os.environ.get("PGPORT", "5432"),
        dbname=os.environ.get("PGDATABASE", "newsdb"),
        user=os.environ.get("PGUSER", "postgres"),
    )
    conn.autocommit = True
    cur = conn.cursor()

    select_sql = (
        "SELECT id, title FROM articles_enriched "
        "WHERE category IS NULL ORDER BY id"
    )
    if args.limit:
        cur.execute(select_sql + " LIMIT %s", (args.limit,))
        print("TEST MODE: only", args.limit, "rows will be attempted.")
    else:
        cur.execute(select_sql)
    rows = cur.fetchall()
    total = len(rows)
    print("Rows still without a category:", total)
    if total == 0:
        print("Nothing to do. Every row already has a category.")
        return

    done = 0
    failed = []
    stopped_by_limit = False
    stopped_by_network = False
    stopped_by_key = False
    # Titles that are empty after cleaning can never be classified;
    # mark them once here (not once per retry) so a key rotation does
    # not duplicate them in the failed list.
    for row_id, row_title in rows:
        if not clean_title(row_title):
            failed.append((row_id, "empty title"))
    start = 0
    while start < total:
        batch = rows[start:start + args.batch_size]
        ids = [row[0] for row in batch]
        titles = [clean_title(row[1]) for row in batch]
        usable = [(row_id, title) for row_id, title in zip(ids, titles) if title]
        if not usable:
            done += len(batch)
            start += args.batch_size
            continue
        try:
            reply, batch_usage, batch_finish, batch_reasoning = call_groq(
                api_key, args.model, [t for _i, t in usable]
            )
            if args.debug:
                print("DEBUG raw reply (first 800 chars):")
                print(reply[:800])
        except RuntimeError as exc:
            if str(exc) == "INVALID_KEY":
                print("ERROR: the Groq key is invalid (HTTP 401). Stopping.")
                print("Check the key value and run again with a correct key.")
                stopped_by_key = True
                break
            if str(exc) == "LIMIT_REACHED":
                if key_index + 1 < len(api_keys):
                    key_index += 1
                    api_key = api_keys[key_index]
                    print("Key limit reached. Switching to next key (key",
                          key_index + 1, "of", len(api_keys), ").")
                    continue
                print("DAILY LIMIT REACHED on all keys. Progress is saved.")
                print("Run the same command again tomorrow, or with new keys, to continue.")
                stopped_by_limit = True
                break
            if str(exc).startswith("NETWORK_FAILED"):
                print("NETWORK PROBLEM. Progress is saved (this batch stayed NULL).")
                print("Check your internet, then run the same command again to continue.")
                stopped_by_network = True
                break
            print("ERROR on batch starting at id", usable[0][0], ":", exc)
            failed.extend((row_id, str(exc)) for row_id, _t in usable)
            done += len(batch)
            # v8 bug fix: in this while loop, `continue` alone would
            # retry the SAME batch forever. Advance to the next batch.
            start += args.batch_size
            continue
        found = parse_reply(reply, len(usable))
        if not found:
            # Nothing parsed: show the raw reply so the format problem
            # can be fixed instead of burning more tokens blindly.
            print("WARNING: batch parsed 0 lines. Raw reply (first 800 chars):")
            print(reply[:800])
            print("finish_reason:", batch_finish)
            if batch_reasoning:
                print("Reasoning text present, length:", len(batch_reasoning),
                      "- first 300 chars:")
                print(batch_reasoning[:300])
            try:
                with open("categorize_debug.log", "a", encoding="utf-8") as log:
                    log.write("Batch ids: %s\n" % [row_id for row_id, _t in usable])
                    log.write(reply[:2000] + "\n---\n")
            except Exception as log_exc:
                print("Could not write debug log:", log_exc)
        updates = []
        missing = []
        for position, (row_id, _title) in enumerate(usable, start=1):
            if position in found:
                updates.append((found[position], row_id))
            else:
                missing.append((row_id, _title))
        # Retry anything the batch reply missed, together as one smaller
        # batch (one request instead of one per title). Two rounds max.
        still_missing = missing
        batch_limit = False
        for _round in range(2):
            if not still_missing:
                break
            try:
                retry_reply, _retry_usage, _retry_finish, _retry_reasoning = call_groq(
                    api_key, args.model, [t for _i, t in still_missing]
                )
            except RuntimeError as exc:
                if str(exc) == "INVALID_KEY":
                    print("ERROR: the Groq key is invalid (HTTP 401). Stopping.")
                    stopped_by_key = True
                    failed.extend((row_id, "invalid key") for row_id, _t in still_missing)
                    break
                if str(exc) == "LIMIT_REACHED":
                    if key_index + 1 < len(api_keys):
                        key_index += 1
                        api_key = api_keys[key_index]
                        print("Key limit reached during retries. Switching to next key (key",
                              key_index + 1, "of", len(api_keys), ").")
                        batch_limit = True
                        break
                    print("DAILY LIMIT REACHED during retries. Progress is saved.")
                    stopped_by_limit = True
                    failed.extend((row_id, "limit reached") for row_id, _t in still_missing)
                    break
                failed.extend((row_id, str(exc)) for row_id, _t in still_missing)
                still_missing = []
                break
            retry_found = parse_reply(retry_reply, len(still_missing))
            new_missing = []
            for position, (row_id, _title) in enumerate(still_missing, start=1):
                if position in retry_found:
                    updates.append((retry_found[position], row_id))
                else:
                    new_missing.append((row_id, _title))
            still_missing = new_missing
        if batch_limit:
            # Nothing was written yet, so the whole batch is safely
            # retried with the new key (a few tokens are re-spent).
            continue
        for row_id, _title in still_missing:
            failed.append((row_id, "invalid reply after retry"))
        if updates and len(updates) == len(usable):
            cats = {cat for cat, _row_id in updates}
            if len(cats) == 1 and len(updates) >= 50:
                # A whole batch with one identical category can mean a
                # genuinely uniform batch OR a model stuck on one
                # answer. Written as-is, but flagged for a spot-check.
                print("NOTE: every row in this batch was classified as",
                      updates[0][0], "- spot-check a few titles if this looks wrong.")
        if updates:
            cur.executemany(
                "UPDATE articles_enriched SET category = %s WHERE id = %s", updates
            )
        done += len(batch)
        tokens = ""
        if batch_usage and batch_usage.get("total_tokens") is not None:
            tokens = " | tokens this batch: %s" % batch_usage.get("total_tokens")
            details = batch_usage.get("completion_tokens_details") or {}
            if details.get("reasoning_tokens") is not None:
                tokens += " (reasoning %s)" % details.get("reasoning_tokens")
        print("Progress:", done, "/", total, "| categorized this batch:", len(updates),
              tokens, "| finish:", batch_finish)
        start += args.batch_size
        if stopped_by_limit or stopped_by_key:
            break
        if start < total:
            time.sleep(args.delay)

    cur.execute("SELECT category, COUNT(*) FROM articles_enriched GROUP BY category ORDER BY COUNT(*) DESC")
    print("Category counts so far:")
    for category, count in cur.fetchall():
        print(" ", category if category is not None else "(still NULL)", "-", count)
    cur.execute("SELECT COUNT(*) FROM articles_enriched WHERE category IS NULL")
    print("Rows still without a category:", cur.fetchone()[0])
    if failed:
        print("Failed rows (left NULL, never guessed):", len(failed))
        for row_id, reason in failed[:20]:
            print("  id", row_id, "-", reason)
    if stopped_by_network:
        print("Stopped by a network problem. Run again when your connection is back.")
    elif stopped_by_key:
        print("Stopped: the Groq key is invalid. Fix the key and run again.")
    elif stopped_by_limit:
        if len(api_keys) > 1:
            print("Stopped: all keys reached their daily limit. Run again tomorrow or with new keys to continue.")
        else:
            print("Stopped by limit. Run again tomorrow or with a new key to continue.")
    else:
        print("Done.")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
