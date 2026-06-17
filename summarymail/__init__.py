"""summarymail - combine TLDR and The Rundown newsletters into a single digest."""

from .models import Article, FetchedEmail, NewsletterSummary

__all__ = ["Article", "FetchedEmail", "NewsletterSummary", "__version__"]

__version__ = "0.1.0"
