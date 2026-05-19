"""Thin wrapper around the Gmail API."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from .mail_utils import IncomingMail, build_reply_message, encode_message
from .mail_utils import parse_gmail_message, select_thread_messages
from .mail_utils import select_latest_candidate_message


SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def get_gmail_service(credentials_path: Path, token_path: Path) -> Any:
    if not credentials_path.exists():
        raise FileNotFoundError(
            f"Google OAuth credentials not found at {credentials_path}. "
            "Download the desktop OAuth client JSON file and save it there."
        )

    creds = None
    if token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        except ValueError:
            print("Stored Gmail token is invalid. Starting a new Google OAuth flow.")

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                print("Stored Gmail token has expired or was revoked. Starting a new Google OAuth flow.")
                creds = authorize(credentials_path)
        else:
            creds = authorize(credentials_path)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("gmail", "v1", credentials=creds)


def authorize(credentials_path: Path) -> Credentials:
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
    return flow.run_local_server(port=0)


def list_messages(service: Any, query: str, max_results: int | None = None) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    list_kwargs: dict[str, Any] = {"userId": "me", "q": query}
    if max_results is not None:
        list_kwargs["maxResults"] = max_results
    request = service.users().messages().list(**list_kwargs)

    while request is not None:
        result = request.execute()
        messages.extend(result.get("messages", []))
        if max_results is not None and len(messages) >= max_results:
            return messages[:max_results]
        request = service.users().messages().list_next(request, result)

    return messages


def get_message_details(service: Any, msg_id: str, max_body_chars: int) -> IncomingMail:
    msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
    parsed_message = parse_gmail_message(msg, max_body_chars)

    return IncomingMail(
        id=msg_id,
        thread_id=msg.get("threadId", ""),
        subject=parsed_message.subject,
        sender=parsed_message.sender,
        recipient=parsed_message.recipient,
        body=parsed_message.body,
        message_id=parsed_message.message_id,
        date=parsed_message.date,
        internal_date=parsed_message.internal_date,
        thread_messages=(parsed_message,),
        source_message_ids=(msg_id,),
    )


def get_thread_details(
    service: Any,
    thread_id: str,
    msg_id: str,
    max_body_chars: int,
    max_thread_messages: int | None,
) -> IncomingMail:
    thread = service.users().threads().get(userId="me", id=thread_id, format="full").execute()
    parsed_messages = [
        parse_gmail_message(message, max_body_chars)
        for message in thread.get("messages", [])
    ]
    target_message = next(
        (message for message in parsed_messages if message.id == msg_id),
        None,
    )

    if target_message is None:
        return get_message_details(service, msg_id, max_body_chars)

    return IncomingMail(
        id=target_message.id,
        thread_id=thread_id,
        subject=target_message.subject,
        sender=target_message.sender,
        recipient=target_message.recipient,
        body=target_message.body,
        message_id=target_message.message_id,
        date=target_message.date,
        internal_date=target_message.internal_date,
        thread_messages=select_thread_messages(
            parsed_messages,
            max_thread_messages,
            target_message.id,
        ),
        source_message_ids=(target_message.id,),
    )


def get_thread_details_for_candidates(
    service: Any,
    thread_id: str,
    candidate_msg_ids: list[str],
    max_body_chars: int,
    max_thread_messages: int | None,
) -> IncomingMail:
    thread = service.users().threads().get(userId="me", id=thread_id, format="full").execute()
    parsed_messages = [
        parse_gmail_message(message, max_body_chars)
        for message in thread.get("messages", [])
    ]
    target_message = select_latest_candidate_message(parsed_messages, set(candidate_msg_ids))

    if target_message is None:
        return get_message_details(service, candidate_msg_ids[0], max_body_chars)

    return IncomingMail(
        id=target_message.id,
        thread_id=thread_id,
        subject=target_message.subject,
        sender=target_message.sender,
        recipient=target_message.recipient,
        body=target_message.body,
        message_id=target_message.message_id,
        date=target_message.date,
        internal_date=target_message.internal_date,
        thread_messages=select_thread_messages(
            parsed_messages,
            max_thread_messages,
            target_message.id,
        ),
        source_message_ids=tuple(candidate_msg_ids),
    )


def create_draft(service: Any, mail: IncomingMail, reply_text: str) -> None:
    message = build_reply_message(mail, reply_text)
    draft_body = {
        "message": {
            "raw": encode_message(message),
            "threadId": mail.thread_id,
        }
    }
    service.users().drafts().create(userId="me", body=draft_body).execute()


def mark_as_read(service: Any, msg_id: str) -> None:
    service.users().messages().modify(
        userId="me",
        id=msg_id,
        body={"removeLabelIds": ["UNREAD"]},
    ).execute()
