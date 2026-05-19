"""Command line interface for Gmail Autodraft."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

from openai import OpenAI

from .config import Settings, load_settings
from .draft_decision import is_skip_draft_response
from .gmail_api import create_draft, get_gmail_service, get_message_details
from .gmail_api import get_thread_details_for_candidates
from .gmail_api import list_messages
from .gmail_api import mark_as_read
from .llm import generate_reply
from .mail_utils import IncomingMail


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        settings = load_settings(
            dry_run=args.dry_run,
            mark_processed_read=args.mark_read,
            query=args.query,
            max_results=args.max_results,
        )
        run(settings)
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create LLM-assisted Gmail reply drafts for unread messages."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=None,
        help="Generate replies and print a preview without creating Gmail drafts.",
    )
    parser.add_argument(
        "--mark-read",
        action="store_true",
        default=None,
        help="Remove the UNREAD label after a draft was created or a message was skipped.",
    )
    parser.add_argument(
        "--query",
        help='Override the Gmail search query, for example "is:unread in:inbox newer_than:7d".',
    )
    parser.add_argument(
        "--max-results",
        type=int,
        help="Limit the number of Gmail messages processed in one run.",
    )
    return parser.parse_args(argv)


def run(settings: Settings) -> None:
    service = get_gmail_service(settings.credentials_path, settings.token_path)
    openai_client = OpenAI(api_key=settings.openai_api_key)
    messages = list_messages(service, settings.gmail_query, settings.gmail_max_results)

    print(f"Found {len(messages)} Gmail message(s) for query: {settings.gmail_query}")
    if settings.dry_run:
        print("Dry run enabled: no Gmail drafts will be created.")

    work_items = group_messages_by_thread(messages)
    if len(work_items) != len(messages):
        print(f"Processing {len(work_items)} thread(s) after grouping duplicate thread messages.")

    for work_item in work_items:
        if work_item.thread_id:
            mail = get_thread_details_for_candidates(
                service,
                work_item.thread_id,
                work_item.message_ids,
                settings.max_body_chars,
                settings.max_thread_messages,
            )
        else:
            mail = get_message_details(service, work_item.message_ids[0], settings.max_body_chars)
        process_mail(service, openai_client, settings, mail)


def process_mail(service, openai_client: OpenAI, settings: Settings, mail: IncomingMail) -> None:
    subject = mail.subject or "(no subject)"
    print(f"Processing: {subject}")
    mark_ids = mail.source_message_ids or (mail.id,)

    if not mail.body.strip():
        print("  Skipped: no plain text body found.")
        maybe_mark_read(service, settings, mark_ids)
        return

    reply = generate_reply(openai_client, settings, mail)
    if is_skip_draft_response(reply):
        print("  Skipped: no reply needed. No draft created.")
        maybe_mark_read(service, settings, mark_ids)
        return

    if settings.dry_run:
        preview = reply.replace("\n", " ")[:240]
        print(f"  Draft preview: {preview}")
        return

    create_draft(service, mail, reply)
    maybe_mark_read(service, settings, mark_ids)
    print("  Draft created.")


@dataclass(frozen=True)
class WorkItem:
    thread_id: str | None
    message_ids: list[str]


def group_messages_by_thread(messages: list[dict[str, str]]) -> list[WorkItem]:
    grouped_threads: dict[str, list[str]] = {}
    unthreaded: list[WorkItem] = []

    for message in messages:
        msg_id = message["id"]
        thread_id = message.get("threadId")
        if thread_id:
            grouped_threads.setdefault(thread_id, []).append(msg_id)
        else:
            unthreaded.append(WorkItem(None, [msg_id]))

    return [
        *(WorkItem(thread_id, message_ids) for thread_id, message_ids in grouped_threads.items()),
        *unthreaded,
    ]


def maybe_mark_read(service, settings: Settings, msg_ids: tuple[str, ...]) -> None:
    if settings.mark_processed_read and not settings.dry_run:
        for id_to_mark in msg_ids:
            mark_as_read(service, id_to_mark)
