"""Version: 2026-10-29 v3

Tiny connectivity test for the Groq API key.

Reads the key from the GROQ_API_KEY environment variable (never from the
code or from chat) and sends one small request to Groq's OpenAI-compatible
chat completions endpoint. It prints the reply on success, or the exact
error on failure, so you can see whether the key works before the big
category run.

Usage (from any folder, with GROQ_API_KEY set):
  python test_groq_key.py
  python test_groq_key.py --model openai/gpt-oss-20b

If the model name is rejected, check the model list in the Groq console
(model names change over time) and pass another name with --model.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


def main():
    parser = argparse.ArgumentParser(description="Test the Groq API key.")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help="Groq model id (default: %(default)s).")
    args = parser.parse_args()

    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print("ERROR: GROQ_API_KEY is not set in this terminal window.")
        print("Set it first with: $env:GROQ_API_KEY=\"gsk_....\"")
        print("Then run this script again.")
        sys.exit(1)

    payload = {
        "model": args.model,
        "messages": [
            {"role": "user", "content": "Reply with only the word: OK"}
        ],
        "max_tokens": 10,
        "temperature": 0,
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
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
        reply = body["choices"][0]["message"]["content"].strip()
        print("SUCCESS: the key works.")
        print("Model:", args.model)
        print("Model reply:", reply)
        print("Usage:", body.get("usage"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print("FAILED with HTTP status:", exc.code)
        print("Error detail:", detail)
        if exc.code == 401:
            print("Hint: 401 means the key is wrong or was copied incompletely.")
        elif exc.code == 429:
            print("Hint: 429 means a rate limit was hit. Wait a minute and retry.")
        elif exc.code == 400:
            print("Hint: 400 often means the model name is wrong or retired.")
            print("Check the model list in the Groq console and retry with --model.")
        sys.exit(1)
    except Exception as exc:
        print("FAILED with error:", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
