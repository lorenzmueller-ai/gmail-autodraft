import base64
import unittest
from datetime import datetime, timezone

from gmail_autodraft.config import DEFAULT_SYSTEM_PROMPT
from gmail_autodraft.mail_utils import IncomingMail, ThreadMessage, build_reply_message
from gmail_autodraft.mail_utils import build_user_prompt, extract_plain_text
from gmail_autodraft.mail_utils import format_age_since, format_datetime, format_internal_datetime
from gmail_autodraft.mail_utils import normalize_reply_subject, parse_gmail_message
from gmail_autodraft.mail_utils import resolve_timezone, select_latest_candidate_message
from gmail_autodraft.mail_utils import select_thread_messages


def b64url(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def internal_ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


class MailUtilsTests(unittest.TestCase):
    def test_extract_plain_text_from_nested_payload(self):
        payload = {
            "mimeType": "multipart/mixed",
            "parts": [
                {"mimeType": "text/html", "body": {"data": b64url("<p>Hello</p>")}},
                {
                    "mimeType": "multipart/alternative",
                    "parts": [
                        {
                            "mimeType": "text/plain",
                            "body": {"data": b64url("Hello from Gmail")},
                        }
                    ],
                },
            ],
        }

        self.assertEqual(extract_plain_text(payload), "Hello from Gmail")

    def test_normalize_reply_subject_keeps_existing_re_prefix(self):
        self.assertEqual(normalize_reply_subject("Re: Project update"), "Re: Project update")

    def test_build_reply_message_uses_rfc_message_id_for_thread_headers(self):
        mail = IncomingMail(
            id="gmail-internal-id",
            thread_id="thread-1",
            subject="Project update",
            sender="Client <client@example.com>",
            recipient="me@example.com",
            body="Can you take a look?",
            message_id="<message-id@example.com>",
        )

        message = build_reply_message(mail, "Yes, I can take a look.")

        self.assertEqual(message["Subject"], "Re: Project update")
        self.assertEqual(message["In-Reply-To"], "<message-id@example.com>")
        self.assertEqual(message["References"], "<message-id@example.com>")
        self.assertEqual(message["To"], "Client <client@example.com>")

    def test_parse_gmail_message_extracts_headers_labels_and_body(self):
        gmail_message = {
            "id": "msg-1",
            "internalDate": "1710000000000",
            "labelIds": ["SENT"],
            "payload": {
                "headers": [
                    {"name": "Subject", "value": "Offer"},
                    {"name": "From", "value": "Lorenz <lorenz@example.com>"},
                    {"name": "To", "value": "Client <client@example.com>"},
                    {"name": "Date", "value": "Mon, 1 Apr 2026 10:00:00 +0200"},
                    {"name": "Message-ID", "value": "<msg-1@example.com>"},
                ],
                "mimeType": "text/plain",
                "body": {"data": b64url("Offer is valid until 2026-05-31.")},
            },
        }

        parsed = parse_gmail_message(gmail_message, max_body_chars=100)

        self.assertEqual(parsed.subject, "Offer")
        self.assertEqual(parsed.sender, "Lorenz <lorenz@example.com>")
        self.assertEqual(parsed.label_ids, ("SENT",))
        self.assertEqual(parsed.internal_date, 1710000000000)
        self.assertIn("valid until 2026-05-31", parsed.body)

    def test_build_user_prompt_includes_current_mail_and_thread_context(self):
        sent_offer = ThreadMessage(
            id="sent-1",
            subject="Angebot",
            sender="Lorenz <lorenz@example.com>",
            recipient="Kunde <kunde@example.com>",
            body="Das Angebot ist bis zum 31.05.2026 gültig.",
            label_ids=("SENT",),
            internal_date=1,
        )
        incoming_question = ThreadMessage(
            id="incoming-1",
            subject="Re: Angebot",
            sender="Kunde <kunde@example.com>",
            recipient="Lorenz <lorenz@example.com>",
            body="Bis wann ist das Angebot gültig?",
            label_ids=("INBOX", "UNREAD"),
            internal_date=2,
        )
        mail = IncomingMail(
            id="incoming-1",
            thread_id="thread-1",
            subject=incoming_question.subject,
            sender=incoming_question.sender,
            recipient=incoming_question.recipient,
            body=incoming_question.body,
            thread_messages=(sent_offer, incoming_question),
        )

        prompt = build_user_prompt(mail)

        self.assertIn("Aktuelle eingegangene E-Mail", prompt)
        self.assertIn("AUSGEHENDE NACHRICHT VON LORENZ", prompt)
        self.assertIn("AKTUELLE EINGANGSMAIL", prompt)
        self.assertIn("31.05.2026", prompt)

    def test_build_user_prompt_includes_run_time_and_message_age(self):
        message_time = datetime(2026, 5, 15, 8, 30, tzinfo=timezone.utc)
        now = datetime(2026, 5, 17, 8, 30, tzinfo=timezone.utc)
        mail = IncomingMail(
            id="incoming-1",
            thread_id="thread-1",
            subject="Frage zum Angebot",
            sender="Kunde <kunde@example.com>",
            recipient="Lorenz <lorenz@example.com>",
            body="Können Sie die Gültigkeit bestätigen?",
            date="Fri, 15 May 2026 10:30:00 +0200",
            internal_date=internal_ms(message_time),
        )

        prompt = build_user_prompt(mail, now=now, timezone_name="UTC")

        self.assertIn("Aktueller Zeitpunkt des Tool-Laufs: 2026-05-17 08:30 UTC", prompt)
        self.assertIn("Gesendet laut E-Mail-Header: Fri, 15 May 2026 10:30:00 +0200", prompt)
        self.assertIn("Gmail-Zeitpunkt: 2026-05-15 08:30 UTC", prompt)
        self.assertIn("Alter laut Gmail-Zeitpunkt: 2 Tage", prompt)

    def test_format_age_since_handles_hours_and_minutes(self):
        message_time = datetime(2026, 5, 17, 7, 10, tzinfo=timezone.utc)
        now = datetime(2026, 5, 17, 10, 35, tzinfo=timezone.utc)

        self.assertEqual(format_age_since(internal_ms(message_time), now), "3 Std., 25 Min.")

    def test_format_internal_datetime_handles_missing_timestamp(self):
        self.assertEqual(format_internal_datetime(0, "Europe/Berlin"), "unbekannt")

    def test_timezone_resolution_falls_back_to_local_timezone(self):
        timezone_info = resolve_timezone("Missing/Timezone")

        self.assertIsNotNone(timezone_info)
        self.assertIn(
            "Missing/Timezone",
            format_datetime(datetime(2026, 5, 17, 10, 30, tzinfo=timezone.utc), "Missing/Timezone"),
        )

    def test_select_thread_messages_keeps_target_message_when_truncated(self):
        messages = [
            ThreadMessage(id="old-target", subject="", sender="", recipient="", body="", internal_date=1),
            ThreadMessage(id="middle", subject="", sender="", recipient="", body="", internal_date=2),
            ThreadMessage(id="latest", subject="", sender="", recipient="", body="", internal_date=3),
        ]

        selected = select_thread_messages(messages, max_messages=2, target_id="old-target")

        self.assertEqual([message.id for message in selected], ["old-target", "latest"])

    def test_select_latest_candidate_message_picks_newest_candidate(self):
        messages = [
            ThreadMessage(id="candidate-old", subject="", sender="", recipient="", body="", internal_date=10),
            ThreadMessage(id="context-newer", subject="", sender="", recipient="", body="", internal_date=30),
            ThreadMessage(id="candidate-new", subject="", sender="", recipient="", body="", internal_date=20),
        ]

        selected = select_latest_candidate_message(
            messages,
            {"candidate-old", "candidate-new"},
        )

        self.assertEqual(selected.id, "candidate-new")

    def test_system_prompt_requires_email_conventions_and_factuality(self):
        self.assertIn("Erfinde niemals Fakten", DEFAULT_SYSTEM_PROMPT)
        self.assertIn("Beginne mit einer passenden Anrede", DEFAULT_SYSTEM_PROMPT)
        self.assertIn("Grußformel", DEFAULT_SYSTEM_PROMPT)
        self.assertIn("Thread-Kontext", DEFAULT_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
