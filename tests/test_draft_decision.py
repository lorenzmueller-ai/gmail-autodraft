import unittest

from gmail_autodraft.draft_decision import is_skip_draft_response


class DraftDecisionTests(unittest.TestCase):
    def test_exact_skip_marker_is_skipped(self):
        self.assertTrue(is_skip_draft_response("KEIN_DRAFT"))

    def test_skip_marker_formatting_variants_are_skipped(self):
        variants = [
            " kein_draft ",
            '"KEIN_DRAFT"',
            "KEIN_DRAFT.",
            "```KEIN_DRAFT```",
            "```text\nKEIN_DRAFT\n```",
            "**KEIN_DRAFT**",
        ]

        for variant in variants:
            with self.subTest(variant=variant):
                self.assertTrue(is_skip_draft_response(variant))

    def test_skip_marker_with_short_explanation_is_skipped(self):
        self.assertTrue(is_skip_draft_response("KEIN_DRAFT - automatische Benachrichtigung"))
        self.assertTrue(is_skip_draft_response("KEIN_DRAFT: Newsletter"))

    def test_regular_reply_is_not_skipped(self):
        reply = "Sehr geehrte Frau Schmidt,\n\nvielen Dank für Ihre Nachricht."

        self.assertFalse(is_skip_draft_response(reply))

    def test_regular_reply_mentioning_marker_is_not_skipped(self):
        reply = "Der interne Status KEIN_DRAFT ist hier nicht relevant."

        self.assertFalse(is_skip_draft_response(reply))


if __name__ == "__main__":
    unittest.main()
