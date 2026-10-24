"""
utils.py - Shared helpers used by ALL 3 phases.

Beginner idea to remember:
An article webpage is just HTML. Different sites use different HTML
for the same thing, so we try several common places in order:
1. <meta> tags in <head>  (most reliable - sites put them there for Google)
2. Visible tags like <h1>, <time>, <p>
"""

from bs4 import BeautifulSoup


def _meta(soup, *names):
    """Return content= of the first matching <meta> tag, or ''."""
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return ""


def extract_article(html: str, url: str, source_name: str, feed_entry=None) -> dict:
    """
    Turn raw HTML into our clean row:
    source, url, title, content, published_time, author
    feed_entry (from feedparser) is our backup if the page blocks us -
    RSS already gives us title / time / author sometimes.
    """
    soup = BeautifulSoup(html, "lxml") if html else BeautifulSoup("", "lxml")
    feed_entry = feed_entry or {}

    # --- TITLE: meta -> <h1> -> RSS title ---
    title = _meta(soup, "og:title", "twitter:title")
    if not title and soup.find("h1"):
        title = soup.find("h1").get_text(strip=True)
    if not title:
        title = feed_entry.get("title", "")

    # --- TIME: meta -> <time datetime=""> -> RSS published ---
    published = _meta(soup, "article:published_time", "datePublished", "publish-date")
    if not published:
        t = soup.find("time")
        if t:
            published = t.get("datetime") or t.get_text(strip=True)
    if not published:
        published = feed_entry.get("published", "") or feed_entry.get("updated", "")

    # --- AUTHOR: meta -> common author classes -> RSS author ---
    author = _meta(soup, "author", "article:author", "byl")
    if not author:
        for sel in ["[rel='author']", ".author", ".byline", "[class*='author']", "[class*='byline']"]:
            el = soup.select_one(sel)
            if el and el.get_text(strip=True):
                author = el.get_text(strip=True)
                break
    if not author:
        author = feed_entry.get("author", "")

    # --- CONTENT: all <p> inside <article> if present, else all <p> ---
    container = soup.find("article") or soup.body or soup
    paragraphs = []
    for p in container.find_all("p"):
        text = p.get_text(" ", strip=True)
        # Skip tiny lines like "Advertisement", menus, cookie notices
        if len(text) > 40:
            paragraphs.append(text)
    content = "\n".join(paragraphs)
    if not content and feed_entry.get("summary"):
        content = BeautifulSoup(feed_entry["summary"], "lxml").get_text(" ", strip=True)

    return {
        "source": source_name,
        "url": url,
        "title": title,
        "content": content[:8000],  # keep CSV manageable
        "published_time": published,
        "author": author,
    }


def looks_blocked(html: str, status_code: int = 200) -> bool:
    """Phase 1 uses this to decide: 'should I send this URL to Phase 2?'"""
    if status_code in (401, 403, 429):
        return True
    low = (html or "").lower()[:8000]
    return any(word in low for word in [
        "are you a robot", "captcha", "cloudflare", "access denied",
        "subscribe to continue", "just a moment...", "verify you are human",
    ])


def looks_like_captcha(html: str) -> bool:
    """Phase 3 uses this - stricter CAPTCHA / challenge detection."""
    low = (html or "").lower()
    return any(word in low for word in [
        "recaptcha", "hcaptcha", "cf-challenge", "turnstile",
        "verify you are human", "just a moment...",
    ])
