"""Configuration loading for summarymail.

Values are read from environment variables (optionally populated from a `.env`
file). Newsletter source matching rules live here too so they are easy to tweak.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

try:  # python-dotenv is optional at runtime
    from dotenv import load_dotenv
except Exception:  # pragma: no cover - only hit when dependency missing
    def load_dotenv(*_args, **_kwargs):  # type: ignore
        return False


# Maps a canonical source name to substrings that may appear in the From header.
# Matching is case-insensitive. Add more newsletters here to extend coverage.
DEFAULT_SOURCE_MATCHERS: Dict[str, List[str]] = {
    "TLDR": ["tldr.tech", "dan@tldrnewsletter.com", "tldrnewsletter", "@tldr"],
    "The Rundown": ["therundown.ai", "rundown", "news@daily.therundown.ai"],
}


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass
class Config:
    # IMAP (reading newsletters)
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    imap_username: str = ""
    imap_password: str = ""
    imap_mailbox: str = "INBOX"

    # SMTP (sending the digest)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    # Delivery
    email_from: str = ""
    email_to: List[str] = field(default_factory=list)

    # Behaviour
    lookback_days: int = 1

    # Summarization
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = ""

    source_matchers: Dict[str, List[str]] = field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_SOURCE_MATCHERS.items()}
    )

    @classmethod
    def from_env(cls, dotenv_path: Optional[str] = None) -> "Config":
        load_dotenv(dotenv_path) if dotenv_path else load_dotenv()

        smtp_username = os.getenv("SMTP_USERNAME") or os.getenv("IMAP_USERNAME", "")
        smtp_password = os.getenv("SMTP_PASSWORD") or os.getenv("IMAP_PASSWORD", "")
        email_from = os.getenv("EMAIL_FROM") or os.getenv("IMAP_USERNAME", "")

        recipients_raw = os.getenv("EMAIL_TO", "")
        recipients = [r.strip() for r in recipients_raw.split(",") if r.strip()]

        return cls(
            imap_host=os.getenv("IMAP_HOST", "imap.gmail.com"),
            imap_port=_get_int("IMAP_PORT", 993),
            imap_username=os.getenv("IMAP_USERNAME", ""),
            imap_password=os.getenv("IMAP_PASSWORD", ""),
            imap_mailbox=os.getenv("IMAP_MAILBOX", "INBOX"),
            smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com"),
            smtp_port=_get_int("SMTP_PORT", 587),
            smtp_username=smtp_username,
            smtp_password=smtp_password,
            smtp_use_tls=_get_bool("SMTP_USE_TLS", True),
            email_from=email_from,
            email_to=recipients,
            lookback_days=_get_int("LOOKBACK_DAYS", 1),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            openai_base_url=os.getenv("OPENAI_BASE_URL", ""),
        )

    def classify_sender(self, sender: str) -> Optional[str]:
        """Return the canonical source name for a From header, or None."""
        low = (sender or "").lower()
        for source, needles in self.source_matchers.items():
            if any(n.lower() in low for n in needles):
                return source
        return None

    def validate_for_fetch(self) -> List[str]:
        problems = []
        if not self.imap_host:
            problems.append("IMAP_HOST is required")
        if not self.imap_username:
            problems.append("IMAP_USERNAME is required")
        if not self.imap_password:
            problems.append("IMAP_PASSWORD is required")
        return problems

    def validate_for_send(self) -> List[str]:
        problems = []
        if not self.smtp_host:
            problems.append("SMTP_HOST is required")
        if not self.email_from:
            problems.append("EMAIL_FROM is required")
        if not self.email_to:
            problems.append("EMAIL_TO is required")
        return problems
