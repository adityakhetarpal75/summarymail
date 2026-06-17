# summarymail

Summarize the **TLDR** and **The Rundown** newsletter emails into a single,
clean digest email — all the news in one place, with the top highlights pulled
to the top.

`summarymail` reads recent newsletter issues from your mailbox over IMAP,
extracts the individual stories, summarizes them (using OpenAI when configured,
or a built-in extractive summarizer otherwise), and produces one combined
digest. It can print a preview, write the digest to an HTML file, or email it to
you over SMTP.

## How it works

```
IMAP inbox ──▶ fetch TLDR + Rundown ──▶ parse stories ──▶ summarize ──▶ combine ──▶ email / preview
```

1. **Fetch** — connects to your mailbox and finds recent emails from TLDR and
   The Rundown (matched by sender address).
2. **Parse** — extracts each story's headline, blurb, and link, filtering out
   ads, sponsors, and unsubscribe/footer noise.
3. **Summarize** — condenses each issue into highlights + per-story one-liners.
   Uses the OpenAI API if `OPENAI_API_KEY` is set; otherwise falls back to a
   dependency-free extractive summarizer so it always works.
4. **Combine** — merges everything into one digest with a "Top Highlights"
   section followed by a section per newsletter.
5. **Deliver** — emails the digest (HTML + plaintext) via SMTP, or previews it.

## Install

```bash
pip install -r requirements.txt
```

Requires Python 3.10+.

## Configure

Copy the example env file and fill in your mailbox details:

```bash
cp .env.example .env
```

Key settings (see `.env.example` for the full list):

| Variable | Purpose |
| --- | --- |
| `IMAP_HOST` / `IMAP_PORT` | Mailbox server to read newsletters from |
| `IMAP_USERNAME` / `IMAP_PASSWORD` | Login (use an **App Password** for Gmail) |
| `SMTP_HOST` / `SMTP_PORT` | Server used to send the digest |
| `EMAIL_FROM` / `EMAIL_TO` | Sender and (comma-separated) recipients |
| `LOOKBACK_DAYS` | How many days back to search (default `1`) |
| `OPENAI_API_KEY` | Optional — enables LLM summaries |
| `OPENAI_MODEL` | Model to use (default `gpt-4o-mini`) |

> **Gmail:** enable 2FA and create an
> [App Password](https://support.google.com/accounts/answer/185833); use it as
> `IMAP_PASSWORD` / `SMTP_PASSWORD`.

## Usage

Preview the digest without sending (also writes an HTML file):

```bash
python -m summarymail --dry-run --output out/digest.html
```

Fetch, summarize, and email the combined digest:

```bash
python -m summarymail
```

Look further back than the configured window:

```bash
python -m summarymail --since-days 3
```

### Options

| Flag | Description |
| --- | --- |
| `--dry-run` | Print the digest (and write it if `--output` is set) without emailing |
| `--output PATH` | Write the HTML digest to a file |
| `--since-days N` | Override `LOOKBACK_DAYS` |
| `--env-file PATH` | Load configuration from a specific `.env` file |

### Run on a schedule

Add a cron entry to receive a digest every morning at 8am:

```cron
0 8 * * *  cd /path/to/summarymail && /usr/bin/python3 -m summarymail >> /var/log/summarymail.log 2>&1
```

## Adding more newsletters

Source matching lives in `summarymail/config.py` (`DEFAULT_SOURCE_MATCHERS`).
Add a canonical name and the sender substrings to match, and that newsletter
will be picked up, summarized, and given its own section in the digest.

## Development

```bash
pip install -r requirements.txt pytest
python -m pytest
```

The parser, summarizer fallback, and digest builder are all pure functions with
unit tests and require no network access.

## Project layout

```
summarymail/
  config.py        # env-driven configuration + sender matching
  models.py        # dataclasses (FetchedEmail, Article, NewsletterSummary)
  email_client.py  # IMAP fetch + SMTP send
  parser.py        # HTML/text -> articles, noise filtering
  summarizer.py    # OpenAI summarizer + extractive fallback
  digest.py        # combined HTML + plaintext digest builder
  cli.py           # command-line orchestration
tests/             # unit tests
```
