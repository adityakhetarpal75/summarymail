from summarymail.config import Config
from summarymail.models import FetchedEmail
from summarymail.summarizer import extractive_highlights, summarize_email


def test_extractive_highlights_returns_sentences():
    text = (
        "OpenAI released a new model today. The model improves reasoning. "
        "Reasoning benchmarks improved across the board. The weather is nice. "
        "Many developers are excited about the new reasoning model."
    )
    highlights = extractive_highlights(text, max_items=3)
    assert 1 <= len(highlights) <= 3
    assert all(isinstance(h, str) and h for h in highlights)


def test_summarize_email_fallback_without_api_key():
    html = """
    <p><a href="https://example.com/a">First big story about AI (3 minute read)</a></p>
    <p>A detailed description of the first story that explains what happened.</p>
    <p><a href="https://example.com/b">Second story about chips (2 minute read)</a></p>
    <p>A detailed description of the second story with plenty of context here.</p>
    """
    email = FetchedEmail(
        source="TLDR", subject="TLDR 2026-06-17", sender="dan@tldrnewsletter.com",
        date=None, text="", html=html,
    )
    config = Config()  # no OPENAI_API_KEY
    summary = summarize_email(email, config)
    assert summary.source == "TLDR"
    assert summary.highlights
    assert len(summary.items) >= 2
    assert any("First big story" in i.title for i in summary.items)
