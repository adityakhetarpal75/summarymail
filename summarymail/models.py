"""Shared data models for summarymail."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class FetchedEmail:
    """A raw newsletter email pulled from the mailbox."""

    source: str  # e.g. "TLDR" or "The Rundown"
    subject: str
    sender: str
    date: Optional[datetime]
    text: str
    html: str = ""

    @property
    def best_body(self) -> str:
        """Return the richest body available (HTML preferred, falls back to text)."""
        return self.html or self.text


@dataclass
class Article:
    """A single news item extracted from a newsletter."""

    title: str
    body: str = ""
    url: str = ""
    source: str = ""

    def is_meaningful(self) -> bool:
        return bool(self.title.strip()) and len(self.title.strip()) > 3


@dataclass
class NewsletterSummary:
    """The summarized output for one newsletter source."""

    source: str
    subject: str
    date: Optional[datetime]
    highlights: List[str] = field(default_factory=list)
    items: List[Article] = field(default_factory=list)
