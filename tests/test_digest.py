from summarymail.digest import build_digest, build_html, build_plaintext, build_subject
from summarymail.models import Article, NewsletterSummary


def _summaries():
    tldr = NewsletterSummary(
        source="TLDR",
        subject="TLDR 2026-06-17",
        date=None,
        highlights=["Acme ships a new AI chip.", "Startup raises $50M."],
        items=[
            Article("Acme ships a new AI chip", "Doubles throughput.",
                    "https://example.com/a", "TLDR"),
            Article("Startup raises $50M", "Series B funding.",
                    "https://example.com/b", "TLDR"),
        ],
    )
    rundown = NewsletterSummary(
        source="The Rundown",
        subject="The Rundown AI",
        date=None,
        highlights=["OpenAI releases a new model."],
        items=[
            Article("OpenAI releases a new model", "Better reasoning.",
                    "https://example.com/c", "The Rundown"),
        ],
    )
    return [tldr, rundown]


def test_build_subject_includes_sources():
    subject = build_subject(_summaries())
    assert "TLDR" in subject
    assert "The Rundown" in subject


def test_build_html_contains_highlights_and_items():
    html = build_html(_summaries())
    assert "Top Highlights" in html
    assert "Acme ships a new AI chip" in html
    assert "OpenAI releases a new model" in html
    assert 'href="https://example.com/a"' in html
    # interleaving puts both sources into highlights
    assert html.count("badge") >= 2


def test_build_plaintext_lists_all_items():
    text = build_plaintext(_summaries())
    assert "TOP HIGHLIGHTS" in text
    assert "Acme ships a new AI chip" in text
    assert "OpenAI releases a new model" in text
    assert "https://example.com/b" in text


def test_build_digest_returns_three_parts():
    subject, html, text = build_digest(_summaries())
    assert subject and html and text


def test_empty_summaries_render_gracefully():
    subject, html, text = build_digest([])
    assert "No newsletter content" in html
    assert "No newsletter content" in text
