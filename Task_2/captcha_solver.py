"""
captcha_solver.py - Automatic CAPTCHA handling for the 100,000-article
project. NO manual filling: the trainer's rule is that code does it.

THE IDEA THE TRAINER DESCRIBED, EXPLAINED PLAINLY:
Some websites guard a page with a puzzle (a CAPTCHA). For the classic
kind (reCAPTCHA v2, hCaptcha) the page itself carries a public ID
called a "sitekey" - it sits in the page code like this:
    <div class="g-recaptcha" data-sitekey="6LeAb12..."></div>
That sitekey is NOT a secret; it is the site's own public identity
number, visible to anyone who views the page source. The solving
flow, all done by code, is:
  1. Code reads the sitekey out of the page HTML (nothing typed by hand).
  2. Code sends the sitekey + the page address to a solving service
     (for example 2Captcha - any compatible service works).
  3. The service's AI (or its human pool) solves the puzzle and
     returns a long answer string called a "token".
  4. Code puts that token into the page's hidden answer box and
     submits the form - exactly as a human pressing "submit" would.
So the "code the website sends" is the token, and the "ID in the
files" is the sitekey. Both move through code; a human never types.

HONEST LIMITS - READ BEFORE RELYING ON THIS:
- This works ONLY for classic puzzle CAPTCHAs (reCAPTCHA v2, hCaptcha).
- It does NOT work for behaviour guards: DataDome "Press & Hold",
  PerimeterX sliders, Cloudflare Turnstile scores. Those check the
  browser itself, not a puzzle - Project 2 proved this on Bloomberg,
  where even a human press failed inside a code-driven browser.
  Such links are NEVER sent to a solver (that would waste money);
  they go straight to the fallback, honestly reported.
- Solving services charge per solve (roughly $1-3 per 1,000) and each
  solve takes 10-60 seconds. That is why the solver runs ONLY on the
  small queue of links that actually hit a classic CAPTCHA - never on
  the whole 100,000.
- The API key lives in the CAPTCHA_API_KEY environment variable only.
  Never type it in code, never commit it to GitHub.
"""
import re
import time

import requests

SOLVER_URL = "https://2captcha.com"


def detect_captcha(html):
    """What kind of guard is on this page, if any?
    Returns 'recaptcha', 'hcaptcha', 'datadome', 'perimeterx',
    'turnstile', or None."""
    low = (html or "").lower()
    if "g-recaptcha" in low or "data-sitekey" in low:
        return "recaptcha"
    if "h-captcha" in low:
        return "hcaptcha"
    if "datadome" in low or "are you a robot" in low:
        return "datadome"
    if "perimeterx" in low or ("press & hold" in low and "access to this page has been denied" in low):
        return "perimeterx"
    if "cf-turnstile" in low or "challenges.cloudflare.com" in low:
        return "turnstile"
    return None


def extract_sitekey(html):
    """The site's public ID, read out of the page code by code."""
    m = re.search(r'data-sitekey="([^"]+)"', html or "")
    return m.group(1) if m else None


def solve_with_service(sitekey, page_url, api_key, kind="recaptcha", timeout=150):
    """Ask the solving service for a token. Returns the token string,
    or None if it fails/times out. Costs one paid solve per call."""
    if not api_key:
        print("  CAPTCHA solver: no CAPTCHA_API_KEY set - skipping paid solve.")
        return None
    method = "userrecaptcha" if kind == "recaptcha" else "hcaptcha"
    try:
        r = requests.post(f"{SOLVER_URL}/in.php", data={
            "key": api_key, "method": method,
            "googlekey": sitekey, "pageurl": page_url}, timeout=30)
        if not r.text.startswith("OK|"):
            print(f"  CAPTCHA solver: service refused the job ({r.text[:60]}).")
            return None
        job_id = r.text.split("|", 1)[1]
        waited = 0
        while waited < timeout:
            time.sleep(5)
            waited += 5
            r = requests.get(f"{SOLVER_URL}/res.php",
                             params={"key": api_key, "action": "get", "id": job_id},
                             timeout=30)
            if r.text.startswith("OK|"):
                return r.text.split("|", 1)[1]
            if r.text != "CAPCHA_NOT_READY":
                print(f"  CAPTCHA solver: job ended ({r.text[:60]}).")
                return None
        print("  CAPTCHA solver: timed out waiting for the token.")
        return None
    except Exception as e:
        print(f"  CAPTCHA solver: error ({type(e).__name__}: {str(e)[:100]}).")
        return None


def inject_token_and_submit(page, token, kind="recaptcha"):
    """Put the token into the page's hidden answer box and submit,
    the way a human pressing the button would. Returns True/False."""
    field = ("textarea[name='g-recaptcha-response']" if kind == "recaptcha"
             else "textarea[name='h-captcha-response']")
    try:
        page.evaluate(f"""() => {{
            const box = document.querySelector("{field}");
            if (box) {{ box.value = {token!r}; }}
            const form = box ? box.closest('form') : null;
            if (form) {{ form.submit(); return true; }}
            return false;
        }}""")
        page.wait_for_timeout(3000)
        return True
    except Exception:
        return False
