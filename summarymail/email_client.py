"""Mailbox access: fetch newsletters over IMAP and send the digest over SMTP."""

from __future__ import annotations

import email
import imaplib
import smtplib
from email.header import decode_header, make_header
from email.message import EmailMessage, Message
from email.utils import formataddr, parsedate_to_datetime
from datetime import datetime, timedelta
from typing import List, Optional

from .config import Config
from .models import FetchedEmail


def _decode(value: Optional[str]) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _get_body(msg: Message) -> tuple[str, str]:
    """Return (text, html) bodies from an email message."""
    text_parts: List[str] = []
    html_parts: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if "attachment" in disp.lower():
                continue
            payload = _decode_part(part)
            if not payload:
                continue
            if ctype == "text/plain":
                text_parts.append(payload)
            elif ctype == "text/html":
                html_parts.append(payload)
    else:
        payload = _decode_part(msg)
        if msg.get_content_type() == "text/html":
            html_parts.append(payload)
        else:
            text_parts.append(payload)

    return "\n".join(text_parts).strip(), "\n".join(html_parts).strip()


def _decode_part(part: Message) -> str:
    try:
        payload = part.get_payload(decode=True)
        if payload is None:
            return ""
        charset = part.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace")
    except Exception:
        try:
            return str(part.get_payload())
        except Exception:
            return ""


def fetch_newsletters(config: Config) -> List[FetchedEmail]:
    """Connect to IMAP and return newsletter emails within the lookback window."""
    problems = config.validate_for_fetch()
    if problems:
        raise ValueError("Cannot fetch newsletters: " + "; ".join(problems))

    since = (datetime.now() - timedelta(days=config.lookback_days)).strftime("%d-%b-%Y")

    conn = imaplib.IMAP4_SSL(config.imap_host, config.imap_port)
    try:
        conn.login(config.imap_username, config.imap_password)
        conn.select(config.imap_mailbox)

        uids: set[bytes] = set()
        # Search per known sender substring to limit results to relevant mail.
        for needles in config.source_matchers.values():
            for needle in needles:
                if "@" not in needle and "." not in needle:
                    continue
                try:
                    typ, data = conn.search(
                        None, "SINCE", since, "FROM", f'"{needle}"'
                    )
                except imaplib.IMAP4.error:
                    continue
                if typ == "OK" and data and data[0]:
                    uids.update(data[0].split())

        results: List[FetchedEmail] = []
        for uid in sorted(uids):
            typ, msg_data = conn.fetch(uid, "(RFC822)")
            if typ != "OK" or not msg_data:
                continue
            raw = next((d[1] for d in msg_data if isinstance(d, tuple)), None)
            if raw is None:
                continue
            msg = email.message_from_bytes(raw)
            sender = _decode(msg.get("From"))
            source = config.classify_sender(sender)
            if not source:
                continue
            subject = _decode(msg.get("Subject"))
            date = _parse_date(msg.get("Date"))
            text, html = _get_body(msg)
            results.append(
                FetchedEmail(
                    source=source,
                    subject=subject,
                    sender=sender,
                    date=date,
                    text=text,
                    html=html,
                )
            )

        results.sort(key=lambda e: (e.source, e.date or datetime.min))
        return results
    finally:
        try:
            conn.close()
        except Exception:
            pass
        try:
            conn.logout()
        except Exception:
            pass


def _parse_date(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw)
    except Exception:
        return None


def send_digest(
    config: Config, subject: str, html_body: str, text_body: str
) -> None:
    """Send the combined digest via SMTP."""
    problems = config.validate_for_send()
    if problems:
        raise ValueError("Cannot send digest: " + "; ".join(problems))

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("summarymail", config.email_from))
    msg["To"] = ", ".join(config.email_to)
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    if config.smtp_use_tls:
        server = smtplib.SMTP(config.smtp_host, config.smtp_port)
        server.starttls()
    else:
        server = smtplib.SMTP_SSL(config.smtp_host, config.smtp_port)
    try:
        if config.smtp_username:
            server.login(config.smtp_username, config.smtp_password)
        server.send_message(msg)
    finally:
        try:
            server.quit()
        except Exception:
            pass
