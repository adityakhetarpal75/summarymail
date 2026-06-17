"""Command-line entry point for summarymail.

Examples:
    # Fetch, summarize and email the combined digest
    python -m summarymail

    # Preview without sending (writes HTML + prints plaintext)
    python -m summarymail --dry-run --output out/digest.html

    # Look further back than the configured window
    python -m summarymail --since-days 3
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import List

from .config import Config
from .digest import build_digest
from .models import NewsletterSummary


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="summarymail",
        description="Summarize TLDR and The Rundown newsletters into one digest email.",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not send email; print the digest (and write it if --output is set).",
    )
    p.add_argument(
        "--output",
        metavar="PATH",
        help="Write the HTML digest to this path.",
    )
    p.add_argument(
        "--since-days",
        type=int,
        default=None,
        help="Override how many days back to search for newsletters.",
    )
    p.add_argument(
        "--env-file",
        metavar="PATH",
        default=None,
        help="Path to a .env file to load configuration from.",
    )
    return p


def run(argv: List[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    config = Config.from_env(args.env_file)
    if args.since_days is not None:
        config.lookback_days = args.since_days

    # Imported lazily so --help works without network deps installed.
    from .email_client import fetch_newsletters, send_digest
    from .summarizer import summarize_email

    problems = config.validate_for_fetch()
    if problems:
        print("Configuration error:", file=sys.stderr)
        for prob in problems:
            print(f"  - {prob}", file=sys.stderr)
        print("\nCopy .env.example to .env and fill in your mailbox details.",
              file=sys.stderr)
        return 2

    print(f"Fetching newsletters from the last {config.lookback_days} day(s)...")
    try:
        emails = fetch_newsletters(config)
    except Exception as exc:  # surface network/auth errors cleanly
        print(f"Failed to fetch newsletters: {exc}", file=sys.stderr)
        return 1

    if not emails:
        print("No TLDR or Rundown emails found in the lookback window.")
        if not args.dry_run:
            return 0

    print(f"Found {len(emails)} newsletter email(s). Summarizing...")
    if config.openai_api_key:
        print(f"  Using OpenAI model: {config.openai_model}")
    else:
        print("  No OPENAI_API_KEY set; using built-in extractive summarizer.")

    summaries: List[NewsletterSummary] = []
    for em in emails:
        print(f"  - [{em.source}] {em.subject}")
        summaries.append(summarize_email(em, config))

    subject, html_body, text_body = build_digest(summaries)

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(html_body)
        print(f"Wrote HTML digest to {args.output}")

    if args.dry_run:
        print("\n" + "=" * 60)
        print(f"SUBJECT: {subject}")
        print("=" * 60)
        print(text_body)
        return 0

    send_problems = config.validate_for_send()
    if send_problems:
        print("Cannot send digest:", file=sys.stderr)
        for prob in send_problems:
            print(f"  - {prob}", file=sys.stderr)
        return 2

    print(f"Sending digest to {', '.join(config.email_to)}...")
    try:
        send_digest(config, subject, html_body, text_body)
    except Exception as exc:
        print(f"Failed to send digest: {exc}", file=sys.stderr)
        return 1
    print("Digest sent.")
    return 0


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
