# Gmail Autodraft

Gmail Autodraft is a small Python CLI that reads unread Gmail inbox messages,
asks an OpenAI model for a concise reply, and saves the result as a Gmail draft.
It never sends email automatically.

## Features

- Reads Gmail messages with a configurable Gmail search query.
- Extracts plain text from nested MIME payloads.
- Uses Gmail thread context for higher-quality replies.
- Generates short, professional reply drafts with the OpenAI API.
- Saves replies as Gmail drafts in the original thread.
- Creates at most one draft per Gmail thread, even when several messages in the
  thread match the search query.
- Skips notifications, newsletters, spam, and no-reply messages without creating drafts.
- Supports dry runs and an optional `--mark-read` mode.
- Keeps OAuth tokens, API keys, and Google credentials out of Git.

## Requirements

- Python 3.10 or newer
- A Gmail account with Gmail API access enabled
- A Google OAuth desktop client JSON file
- An OpenAI API key

## Setup

```powershell
git clone https://github.com/lorenzmueller-hh/gmail-autodraft.git
cd gmail-autodraft
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Then set `OPENAI_API_KEY` in `.env`.

## Google OAuth Setup

1. Open the Google Cloud Console.
2. Enable the Gmail API for your project.
3. Configure the OAuth consent screen.
4. Create an OAuth 2.0 Client ID for a desktop app.
5. Download the JSON file and save it as `credentials.json` in the project root.

On the first run, Google opens a browser login flow and writes `token.json`.
Both files are intentionally ignored by Git.

## Usage

Create Gmail drafts for unread inbox messages:

```powershell
python autodraft.py
```

Preview generated replies without writing drafts:

```powershell
python autodraft.py --dry-run
```

Process a custom Gmail query:

```powershell
python autodraft.py --query "is:unread in:inbox newer_than:7d"
```

Mark processed messages as read after a draft was created or the message was
skipped:

```powershell
python autodraft.py --mark-read
```

After installation as a package, the same command is available as:

```powershell
gmail-autodraft --dry-run
```

## Configuration

Configuration lives in `.env` and can be overridden by CLI flags where noted.

| Variable | Default | Description |
| --- | --- | --- |
| `OPENAI_API_KEY` | required | API key used for reply generation. |
| `OPENAI_MODEL` | `gpt-4.1` | OpenAI model name. |
| `OPENAI_TEMPERATURE` | `0.2` | Sampling temperature for drafts. |
| `MAX_BODY_CHARS` | `3000` | Maximum characters extracted from each email body. |
| `MAX_THREAD_MESSAGES` | `10` | Maximum thread messages sent to the model. Empty means no local limit. |
| `LOCAL_TIMEZONE` | `Europe/Berlin` | Timezone used to format Gmail timestamps and message age. |
| `GMAIL_QUERY` | `is:unread in:inbox` | Gmail search query. Can be overridden with `--query`. |
| `GMAIL_MAX_RESULTS` | `20` | Maximum messages processed per run. Empty means no local limit. |
| `GOOGLE_CREDENTIALS_PATH` | `credentials.json` | OAuth client file path. |
| `GOOGLE_TOKEN_PATH` | `token.json` | OAuth token file path. |
| `MARK_PROCESSED_READ` | `false` | Mark processed messages as read. Can be enabled with `--mark-read`. |
| `DRY_RUN` | `false` | Print previews without creating drafts. Can be enabled with `--dry-run`. |

## Development

Run tests:

```powershell
python -m unittest discover -s tests
```

Run a compile check:

```powershell
python -m compileall gmail_autodraft tests
```

## Security Notes

Do not commit `.env`, `credentials.json`, or `token.json`. If any of these files
were ever pushed to a public repository, rotate the affected keys or OAuth
credentials before continuing.
