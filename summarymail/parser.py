"""Parsing helpers that turn raw newsletter emails into clean text and articles.

TLDR and The Rundown both structure their issues as a series of headline links
followed by a short blurb. We extract those link/blurb pairs when we can, and
always produce a clean plaintext rendering that the summarizer can fall back on.
"""

from __future__ import annotations

import re
from html import unescape
from typing import List, Optional
from urllib.parse import urlparse

from .models import Article, FetchedEmail

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover - dependency optional
    BeautifulSoup = None  # type: ignore


_WS_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")
_TAG_RE = re.compile(r"<[^>]+>")
_URL_RE = re.compile(r"https?://[^\s)>\]]+")
# Reading-time / format annotations newsletters append to headlines.
_READ_SUFFIX_RE = re.compile(
    r"\s*\((?:\d+\s*(?:minute|min)\s*read|github\s*repo|video|pdf|sponsor)\)\s*$",
    re.IGNORECASE,
)

# Links that are navigation / tracking / unsubscribe noise rather than news.
_NOISE_URL_HINTS = (
    "unsubscribe",
    "manage your subscription",
    "list-manage",
    "/preferences",
    "twitter.com/intent",
    "facebook.com/sharer",
    "linkedin.com/share",
    "mailto:",
)

_NOISE_TITLE_HINTS = (
    "unsubscribe",
    "view in browser",
    "view online",
    "advertise",
    "sponsor this newsletter",
    "manage subscription",
    "privacy policy",
    "terms of service",
    "follow us",
)


def _clean_text(value: str) -> str:
    value = unescape(value or "")
    value = value.replace("\u00a0", " ").replace("\r", "")
    value = _WS_RE.sub(" ", value)
    lines = [ln.strip() for ln in value.split("\n")]
    value = "\n".join(lines)
    value = _MULTI_NL_RE.sub("\n\n", value)
    return value.strip()


def html_to_text(html: str) -> str:
    """Render HTML to readable plaintext."""
    if not html:
        return ""
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "head", "title"]):
            tag.decompose()
        for br in soup.find_all("br"):
            br.replace_with("\n")
        block_tags = [
            "p", "div", "li", "tr", "table", "ul", "ol", "blockquote",
            "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
        ]
        for block in soup.find_all(block_tags):
            block.insert_before("\n")
            block.insert_after("\n")
        # Inline strings are joined with a space; inserted "\n" markers preserve
        # block boundaries so paragraph-based extraction still works.
        text = soup.get_text(" ")
    else:  # pragma: no cover - exercised only without bs4
        text = _TAG_RE.sub("\n", html)
    return _clean_text(text)


def _clean_title(title: str) -> str:
    return _READ_SUFFIX_RE.sub("", title).strip(" -–—:|")


def _is_noise_url(url: str) -> bool:
    low = url.lower()
    return any(h in low for h in _NOISE_URL_HINTS)


def _is_noise_title(title: str) -> bool:
    low = title.lower().strip()
    if not low:
        return True
    return any(h in low for h in _NOISE_TITLE_HINTS)


def extract_articles_from_html(html: str, source: str = "") -> List[Article]:
    """Best-effort extraction of (title, url, blurb) news items from HTML."""
    if not html or BeautifulSoup is None:
        return []

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "head", "title"]):
        tag.decompose()

    articles: List[Article] = []
    seen_titles = set()

    for anchor in soup.find_all("a"):
        href = (anchor.get("href") or "").strip()
        title = _clean_text(anchor.get_text(" "))
        if not href or not href.lower().startswith("http"):
            continue
        if _is_noise_url(href) or _is_noise_title(title):
            continue
        title = _clean_title(title)
        if len(title) < 8:
            continue

        # The blurb usually follows the heading in the same block.
        blurb = _find_blurb(anchor)

        key = title.lower()
        if key in seen_titles:
            continue
        seen_titles.add(key)

        articles.append(
            Article(title=title, body=blurb, url=href, source=source)
        )

    return articles


def _find_blurb(anchor) -> str:
    """Heuristically grab the descriptive text near a headline anchor."""
    # Look at the anchor's parent block and any following siblings for prose.
    container = anchor.find_parent(["p", "td", "div", "li"]) or anchor.parent
    if container is None:
        return ""

    text = _clean_text(container.get_text(" "))
    anchor_text = _clean_text(anchor.get_text(" "))
    # Remove the headline itself from the surrounding text.
    if anchor_text and anchor_text in text:
        text = text.replace(anchor_text, "", 1).strip(" -–—:|")

    if len(text) >= 40:
        return text[:600].strip()

    # Otherwise pull from the next sibling block.
    sib = container.find_next_sibling()
    hops = 0
    while sib is not None and hops < 2:
        sib_text = _clean_text(sib.get_text(" ")) if hasattr(sib, "get_text") else ""
        if len(sib_text) >= 40:
            return sib_text[:600].strip()
        sib = sib.find_next_sibling()
        hops += 1
    return text[:600].strip()


def extract_articles_from_text(text: str, source: str = "") -> List[Article]:
    """Fallback extraction when only plaintext is available.

    Treats lines that contain a URL as the boundary of a news item.
    """
    if not text:
        return []

    articles: List[Article] = []
    seen = set()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]

    for para in paragraphs:
        urls = _URL_RE.findall(para)
        urls = [u for u in urls if not _is_noise_url(u)]
        if not urls:
            continue
        without_urls = _URL_RE.sub("", para).strip(" -–—:|\n")
        lines = [ln.strip() for ln in without_urls.split("\n") if ln.strip()]
        if not lines:
            continue
        title = _clean_title(lines[0])
        body = " ".join(lines[1:]).strip()
        if _is_noise_title(title) or len(title) < 8:
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        articles.append(
            Article(title=title[:200], body=body[:600], url=urls[0], source=source)
        )

    return articles


def parse_email(email: FetchedEmail) -> List[Article]:
    """Extract news articles from a fetched email using the best signal available."""
    articles = extract_articles_from_html(email.html, email.source)
    if not articles:
        text = email.text or html_to_text(email.html)
        articles = extract_articles_from_text(text, email.source)
    return [a for a in articles if a.is_meaningful()]


def email_to_clean_text(email: FetchedEmail) -> str:
    """Produce a clean plaintext rendering of an email for summarization."""
    if email.text:
        return _clean_text(email.text)
    return html_to_text(email.html)


def domain_of(url: str) -> Optional[str]:
    try:
        netloc = urlparse(url).netloc
        return netloc.lower().lstrip("www.") or None
    except Exception:
        return None
