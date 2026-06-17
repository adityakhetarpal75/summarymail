from summarymail.models import FetchedEmail
from summarymail.parser import (
    extract_articles_from_html,
    extract_articles_from_text,
    html_to_text,
    parse_email,
)

TLDR_HTML = """
<html><body>
<h2>Big Tech &amp; Startups</h2>
<p><a href="https://example.com/story-a?utm_source=tldr">Acme ships a new AI chip (4 minute read)</a></p>
<p>Acme announced its next-generation accelerator that doubles throughput while
cutting power draw, putting pressure on incumbents.</p>
<p><a href="https://example.com/story-b">Startup raises $50M Series B (2 minute read)</a></p>
<p>The funding will be used to expand the engineering team and ship the product
to enterprise customers in the next quarter.</p>
<p><a href="https://list-manage.com/unsubscribe">Unsubscribe</a></p>
</body></html>
"""

RUNDOWN_TEXT = """
The Rundown AI

OpenAI releases a new model
The model improves reasoning and tool use.
Read more: https://example.com/openai-model

Google ships an update
A new feature lands across products.
https://example.com/google-update

Manage your subscription: https://example.com/unsubscribe
"""


def test_extract_articles_from_html_picks_titles_and_blurbs():
    articles = extract_articles_from_html(TLDR_HTML, source="TLDR")
    titles = [a.title for a in articles]
    assert any("Acme ships a new AI chip" in t for t in titles)
    assert any("Startup raises $50M Series B" in t for t in titles)
    # Unsubscribe / tracking links are filtered out.
    assert all("unsubscribe" not in t.lower() for t in titles)
    first = next(a for a in articles if "Acme" in a.title)
    assert first.url.startswith("https://example.com/story-a")
    assert "next-generation accelerator" in first.body
    # "(4 minute read)" annotations are stripped from titles.
    assert all("minute read" not in t.lower() for t in titles)


def test_extract_articles_from_text_uses_url_boundaries():
    articles = extract_articles_from_text(RUNDOWN_TEXT, source="The Rundown")
    titles = [a.title for a in articles]
    assert any("OpenAI releases a new model" in t for t in titles)
    assert any("Google ships an update" in t for t in titles)
    assert all("unsubscribe" not in (a.url.lower()) for a in articles)


def test_html_to_text_strips_markup():
    text = html_to_text("<p>Hello <b>world</b></p><script>ignore()</script>")
    assert "Hello world" in text
    assert "ignore" not in text


def test_parse_email_prefers_html_then_falls_back():
    email_html = FetchedEmail(
        source="TLDR", subject="s", sender="x", date=None, text="", html=TLDR_HTML
    )
    assert len(parse_email(email_html)) >= 2

    email_text = FetchedEmail(
        source="The Rundown", subject="s", sender="x", date=None,
        text=RUNDOWN_TEXT, html="",
    )
    assert len(parse_email(email_text)) >= 2
