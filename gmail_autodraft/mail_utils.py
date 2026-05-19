"""Pure mail parsing and MIME helpers."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from email.message import EmailMessage
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class ThreadMessage:
    id: str
    subject: str
    sender: str
    recipient: str
    body: str
    date: str = ""
    message_id: str = ""
    label_ids: tuple[str, ...] = ()
    internal_date: int = 0


@dataclass(frozen=True)
class IncomingMail:
    id: str
    thread_id: str
    subject: str
    sender: str
    recipient: str
    body: str
    message_id: str = ""
    date: str = ""
    internal_date: int = 0
    thread_messages: tuple[ThreadMessage, ...] = ()
    source_message_ids: tuple[str, ...] = ()


def headers_from_payload(payload: dict[str, Any]) -> dict[str, str]:
    """Return Gmail payload headers as a case-insensitive lowercase mapping."""

    headers = payload.get("headers", [])
    return {
        str(header.get("name", "")).lower(): str(header.get("value", ""))
        for header in headers
    }


def extract_plain_text(payload: dict[str, Any]) -> str:
    """Extract the first text/plain body from a Gmail message payload."""

    if not payload:
        return ""

    if payload.get("mimeType") == "text/plain" and not payload.get("filename"):
        return decode_body(payload.get("body", {}))

    for part in payload.get("parts", []) or []:
        text = extract_plain_text(part)
        if text:
            return text

    return ""


def parse_gmail_message(message: dict[str, Any], max_body_chars: int) -> ThreadMessage:
    payload = message.get("payload", {})
    headers = headers_from_payload(payload)
    body = extract_plain_text(payload)

    return ThreadMessage(
        id=str(message.get("id", "")),
        subject=headers.get("subject", ""),
        sender=headers.get("from", ""),
        recipient=headers.get("to", ""),
        body=body[:max_body_chars],
        date=headers.get("date", ""),
        message_id=headers.get("message-id", ""),
        label_ids=tuple(message.get("labelIds", [])),
        internal_date=_parse_internal_date(message.get("internalDate")),
    )


def select_thread_messages(
    messages: list[ThreadMessage],
    max_messages: int | None,
    target_id: str,
) -> tuple[ThreadMessage, ...]:
    sorted_messages = sorted(messages, key=lambda message: message.internal_date)
    if max_messages is None or len(sorted_messages) <= max_messages:
        return tuple(sorted_messages)

    selected = sorted_messages[-max_messages:]
    if target_id and not any(message.id == target_id for message in selected):
        target = next((message for message in sorted_messages if message.id == target_id), None)
        if target is not None:
            selected = [target, *selected[1:]]
            selected = sorted(selected, key=lambda message: message.internal_date)
    return tuple(selected)


def select_latest_candidate_message(
    messages: list[ThreadMessage],
    candidate_ids: set[str],
) -> ThreadMessage | None:
    candidates = [message for message in messages if message.id in candidate_ids]
    if not candidates:
        return None
    return max(candidates, key=lambda message: message.internal_date)


def decode_body(body: dict[str, Any]) -> str:
    """Decode a base64url Gmail body payload."""

    data = body.get("data")
    if not data:
        return ""

    padded_data = str(data) + ("=" * (-len(str(data)) % 4))
    decoded = base64.urlsafe_b64decode(padded_data.encode("ascii"))
    return decoded.decode("utf-8", errors="replace")


def build_user_prompt(
    mail: IncomingMail,
    *,
    now: datetime | None = None,
    timezone_name: str = "Europe/Berlin",
) -> str:
    local_timezone = resolve_timezone(timezone_name)
    run_time = normalize_datetime(now or datetime.now(local_timezone), local_timezone)
    thread_context = format_thread_context(mail, now=run_time, timezone_name=timezone_name)

    return f"""Aktuelle eingegangene E-Mail, auf die geantwortet werden soll:
Aktueller Zeitpunkt des Tool-Laufs: {format_datetime(run_time, timezone_name)}
Von: {mail.sender}
An: {mail.recipient}
Gesendet laut E-Mail-Header: {mail.date or "unbekannt"}
Gmail-Zeitpunkt: {format_internal_datetime(mail.internal_date, timezone_name)}
Alter laut Gmail-Zeitpunkt: {format_age_since(mail.internal_date, run_time)}
Betreff: {mail.subject}

Nachricht:
{mail.body}

Thread-Kontext:
{thread_context}"""


def format_thread_context(
    mail: IncomingMail,
    *,
    now: datetime | None = None,
    timezone_name: str = "Europe/Berlin",
) -> str:
    if not mail.thread_messages:
        return "Kein weiterer Thread-Kontext verfuegbar."

    local_timezone = resolve_timezone(timezone_name)
    run_time = normalize_datetime(now or datetime.now(local_timezone), local_timezone)
    formatted_messages = []
    for index, message in enumerate(mail.thread_messages, start=1):
        marker = "AKTUELLE EINGANGSMAIL" if message.id == mail.id else direction_label(message)
        formatted_messages.append(
            f"""[{index}] {marker}
Von: {message.sender}
An: {message.recipient}
Gesendet laut E-Mail-Header: {message.date or "unbekannt"}
Gmail-Zeitpunkt: {format_internal_datetime(message.internal_date, timezone_name)}
Alter laut Gmail-Zeitpunkt: {format_age_since(message.internal_date, run_time)}
Betreff: {message.subject}
Text:
{message.body or "[kein Plain-Text-Inhalt gefunden]"}"""
        )
    return "\n\n---\n\n".join(formatted_messages)


def direction_label(message: ThreadMessage) -> str:
    labels = set(message.label_ids)
    if "SENT" in labels:
        return "AUSGEHENDE NACHRICHT VON LORENZ"
    if "DRAFT" in labels:
        return "ENTWURF"
    if "INBOX" in labels:
        return "EINGEHENDE NACHRICHT"
    return "THREAD-NACHRICHT"


def normalize_reply_subject(subject: str) -> str:
    subject = subject.strip()
    if not subject:
        return "Re:"
    if subject.lower().startswith("re:"):
        return subject
    return f"Re: {subject}"


def build_reply_message(mail: IncomingMail, reply_text: str) -> EmailMessage:
    message = EmailMessage()
    message["To"] = mail.sender
    if mail.recipient:
        message["From"] = mail.recipient
    message["Subject"] = normalize_reply_subject(mail.subject)

    if mail.message_id:
        message["In-Reply-To"] = mail.message_id
        message["References"] = mail.message_id

    message.set_content(reply_text)
    return message


def encode_message(message: EmailMessage) -> str:
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


def resolve_timezone(timezone_name: str) -> tzinfo:
    if timezone_name.upper() == "UTC":
        return timezone.utc

    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        return local_system_timezone()


def local_system_timezone() -> tzinfo:
    local_timezone = datetime.now().astimezone().tzinfo
    return local_timezone or timezone.utc


def normalize_datetime(value: datetime, local_timezone: tzinfo) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=local_timezone)
    return value.astimezone(local_timezone)


def format_internal_datetime(internal_date: int, timezone_name: str) -> str:
    timestamp = internal_date_to_datetime(internal_date, timezone_name)
    if timestamp is None:
        return "unbekannt"
    return format_datetime(timestamp, timezone_name)


def internal_date_to_datetime(internal_date: int, timezone_name: str) -> datetime | None:
    if not internal_date:
        return None

    local_timezone = resolve_timezone(timezone_name)
    return datetime.fromtimestamp(internal_date / 1000, tz=timezone.utc).astimezone(
        local_timezone
    )


def format_datetime(value: datetime, timezone_name: str) -> str:
    local_timezone = resolve_timezone(timezone_name)
    timestamp = normalize_datetime(value, local_timezone)
    return f"{timestamp:%Y-%m-%d %H:%M} {timezone_name}"


def format_age_since(internal_date: int, now: datetime) -> str:
    message_time = internal_date_to_datetime(internal_date, "UTC")
    if message_time is None:
        return "unbekannt"

    current_time = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
    delta = current_time.astimezone(timezone.utc) - message_time
    total_seconds = int(delta.total_seconds())

    if total_seconds < -60:
        return "Zeitstempel liegt in der Zukunft"
    if total_seconds < 60:
        return "weniger als 1 Minute"

    minutes = total_seconds // 60
    hours = minutes // 60
    days = hours // 24

    if days:
        remaining_hours = hours % 24
        if remaining_hours:
            return f"{days} {plural(days, 'Tag', 'Tage')}, {remaining_hours} Std."
        return f"{days} {plural(days, 'Tag', 'Tage')}"
    if hours:
        remaining_minutes = minutes % 60
        if remaining_minutes:
            return f"{hours} Std., {remaining_minutes} Min."
        return f"{hours} Std."
    return f"{minutes} Min."


def plural(value: int, singular: str, plural_value: str) -> str:
    return singular if value == 1 else plural_value


def _parse_internal_date(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
