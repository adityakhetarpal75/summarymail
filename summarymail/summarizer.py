"""Summarization: an OpenAI-backed summarizer with a dependency-free fallback.

The public entry point is `summarize_email`, which returns a `NewsletterSummary`
containing top highlights plus the per-item news list. If no OpenAI key is
configured (or the call fails) we degrade gracefully to a deterministic
extractive summarizer so the tool always produces output.
"""

from __future__ import annotations

import json
import re
from typing import List, Optional

from .config import Config
from .models import Article, FetchedEmail, NewsletterSummary
from .parser import email_to_clean_text, parse_email

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[A-Za-z0-9']+")

_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "to", "of", "in", "on",
    "for", "with", "as", "is", "are", "was", "were", "be", "been", "being",
    "this", "that", "these", "those", "it", "its", "at", "by", "from", "has",
    "have", "had", "will", "would", "can", "could", "should", "may", "might",
    "you", "your", "we", "our", "they", "their", "he", "she", "his", "her",
    "i", "me", "my", "not", "no", "so", "up", "out", "about", "into", "over",
    "new", "more", "also", "than", "just", "like", "get", "got",
}


def _split_sentences(text: str) -> List[str]:
    text = text.replace("\n", " ").strip()
    if not text:
        return []
    sentences = _SENTENCE_RE.split(text)
    return [s.strip() for s in sentences if len(s.strip()) > 0]


def extractive_highlights(text: str, max_items: int = 5) -> List[str]:
    """Rank sentences by term frequency and return the strongest ones."""
    sentences = _split_sentences(text)
    if not sentences:
        return []

    freqs: dict[str, int] = {}
    for sent in sentences:
        for word in _WORD_RE.findall(sent.lower()):
            if word in _STOPWORDS or len(word) < 3:
                continue
            freqs[word] = freqs.get(word, 0) + 1

    if not freqs:
        candidates = sentences
    else:
        scored = []
        for idx, sent in enumerate(sentences):
            words = [w for w in _WORD_RE.findall(sent.lower()) if w not in _STOPWORDS]
            if not words:
                continue
            length = len(words)
            if length < 4 or length > 60:
                continue
            score = sum(freqs.get(w, 0) for w in words) / length
            scored.append((score, idx, sent))
        scored.sort(key=lambda x: x[0], reverse=True)
        top = sorted(scored[: max_items * 2], key=lambda x: x[1])
        candidates = [s for _, _, s in top]

    # De-duplicate while preserving order.
    seen = set()
    out: List[str] = []
    for sent in candidates:
        key = sent.lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        out.append(sent if len(sent) <= 280 else sent[:277] + "...")
        if len(out) >= max_items:
            break
    return out


def _fallback_summary(email: FetchedEmail, articles: List[Article]) -> NewsletterSummary:
    text = email_to_clean_text(email)
    highlights: List[str] = []

    # Prefer concise titles as highlights when we extracted structured items.
    for art in articles[:5]:
        if art.title:
            highlights.append(art.title.rstrip(".") + ".")
    if not highlights:
        highlights = extractive_highlights(text, max_items=5)

    return NewsletterSummary(
        source=email.source,
        subject=email.subject,
        date=email.date,
        highlights=highlights,
        items=articles,
    )


def _build_prompt(email: FetchedEmail, text: str, articles: List[Article]) -> str:
    listed = "\n".join(
        f"- {a.title}" + (f" ({a.url})" if a.url else "") for a in articles[:40]
    )
    return (
        f"Newsletter source: {email.source}\n"
        f"Subject: {email.subject}\n\n"
        "Detected items:\n"
        f"{listed if listed else '(none detected)'}\n\n"
        "Full text:\n"
        f"{text[:12000]}\n"
    )


_SYSTEM_PROMPT = (
    "You are an assistant that condenses tech/AI newsletters. "
    "Given one newsletter issue, return STRICT JSON with this shape:\n"
    '{"highlights": ["..."], "items": [{"title": "...", "summary": "...", "url": "..."}]}\n'
    "Rules: 'highlights' = the 3-5 most important takeaways across the whole issue, "
    "each a single crisp sentence. 'items' = every distinct news story, each with a "
    "short one-sentence summary and its source URL if known. Ignore ads, sponsors, "
    "job listings, and unsubscribe/footer text. Output JSON only, no prose."
)


def _openai_summary(
    email: FetchedEmail, articles: List[Article], config: Config
) -> Optional[NewsletterSummary]:
    try:
        from openai import OpenAI
    except Exception:
        return None

    text = email_to_clean_text(email)
    if not text.strip():
        return None

    kwargs = {"api_key": config.openai_api_key}
    if config.openai_base_url:
        kwargs["base_url"] = config.openai_base_url

    try:
        client = OpenAI(**kwargs)
        resp = client.chat.completions.create(
            model=config.openai_model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": _build_prompt(email, text, articles)},
            ],
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        content = resp.choices[0].message.content or "{}"
        data = json.loads(content)
    except Exception:
        return None

    highlights = [str(h).strip() for h in data.get("highlights", []) if str(h).strip()]
    items: List[Article] = []
    for raw in data.get("items", []):
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title", "")).strip()
        if not title:
            continue
        items.append(
            Article(
                title=title,
                body=str(raw.get("summary", "")).strip(),
                url=str(raw.get("url", "")).strip(),
                source=email.source,
            )
        )

    if not highlights and not items:
        return None
    if not items:  # keep extracted items if the model returned only highlights
        items = articles
    return NewsletterSummary(
        source=email.source,
        subject=email.subject,
        date=email.date,
        highlights=highlights,
        items=items,
    )


def summarize_email(email: FetchedEmail, config: Config) -> NewsletterSummary:
    """Summarize a single newsletter email, using the LLM when available."""
    articles = parse_email(email)

    if config.openai_api_key:
        llm = _openai_summary(email, articles, config)
        if llm is not None:
            return llm

    return _fallback_summary(email, articles)
