import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from gmail_autodraft.config import Settings
from gmail_autodraft.mail_utils import IncomingMail
from gmail_autodraft.main import WorkItem, group_messages_by_thread, maybe_mark_read, run


class MainTests(unittest.TestCase):
    def test_group_messages_by_thread_groups_duplicate_threads_once(self):
        messages = [
            {"id": "msg-1", "threadId": "thread-a"},
            {"id": "msg-2", "threadId": "thread-a"},
            {"id": "msg-3", "threadId": "thread-b"},
            {"id": "msg-4"},
        ]

        grouped = group_messages_by_thread(messages)

        self.assertEqual(
            grouped,
            [
                WorkItem("thread-a", ["msg-1", "msg-2"]),
                WorkItem("thread-b", ["msg-3"]),
                WorkItem(None, ["msg-4"]),
            ],
        )

    def test_run_processes_one_item_per_thread(self):
        settings = Settings(openai_api_key="test-key")
        mail = IncomingMail(
            id="msg-2",
            thread_id="thread-a",
            subject="Question",
            sender="sender@example.com",
            recipient="me@example.com",
            body="Can you answer this?",
            source_message_ids=("msg-1", "msg-2"),
        )

        with (
            patch("gmail_autodraft.main.get_gmail_service", return_value=Mock()),
            patch("gmail_autodraft.main.OpenAI", return_value=Mock()),
            patch(
                "gmail_autodraft.main.list_messages",
                return_value=[
                    {"id": "msg-1", "threadId": "thread-a"},
                    {"id": "msg-2", "threadId": "thread-a"},
                ],
            ),
            patch(
                "gmail_autodraft.main.get_thread_details_for_candidates",
                return_value=mail,
            ) as get_thread_details_for_candidates,
            patch("gmail_autodraft.main.process_mail") as process_mail,
            patch("builtins.print"),
        ):
            run(settings)

        get_thread_details_for_candidates.assert_called_once()
        self.assertEqual(get_thread_details_for_candidates.call_args.args[2], ["msg-1", "msg-2"])
        process_mail.assert_called_once()

    def test_maybe_mark_read_marks_all_source_messages(self):
        settings = SimpleNamespace(mark_processed_read=True, dry_run=False)

        with patch("gmail_autodraft.main.mark_as_read") as mark_as_read:
            maybe_mark_read(Mock(), settings, ("msg-1", "msg-2"))

        self.assertEqual(
            [call.args[1] for call in mark_as_read.call_args_list],
            ["msg-1", "msg-2"],
        )


if __name__ == "__main__":
    unittest.main()
