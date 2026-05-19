"""Helpers for deciding whether a generated response should become a draft."""

from __future__ import annotations

import re


SKIP_DRAFT = "KEIN_DRAFT"


def is_skip_draft_response(reply_text: str) -> bool:
    """Return True when the model output is effectively only the skip marker."""

    normalized = normalize_skip_candidate(reply_text)
    if normalized == SKIP_DRAFT:
        return True

    if normalized.startswith(SKIP_DRAFT):
        tail = normalized.removeprefix(SKIP_DRAFT).strip()
        return not tail or tail in {"-", "--"} or tail.startswith((":", "-", "WEIL ", "BECAUSE ", "REASON "))

    return False


def normalize_skip_candidate(reply_text: str) -> str:
    candidate = strip_code_fence(reply_text.strip())
    candidate = candidate.strip()
    candidate = strip_wrapping_quotes(candidate)
    candidate = candidate.strip("`*_ \t\r\n")
    candidate = candidate.strip(".!;: \t\r\n")
    candidate = re.sub(r"\s+", " ", candidate)
    return candidate.upper()


def strip_code_fence(text: str) -> str:
    match = re.fullmatch(r"```\s*(?:[A-Za-z0-9_-]+\n)?(.*?)\s*```", text, flags=re.DOTALL)
    if match:
        return match.group(1)
    return text


def strip_wrapping_quotes(text: str) -> str:
    quote_pairs = {
        '"': '"',
        "'": "'",
        "`": "`",
        "“": "”",
        "„": "“",
        "‚": "‘",
    }

    previous = None
    current = text.strip()
    while previous != current and len(current) >= 2:
        previous = current
        closing = quote_pairs.get(current[0])
        if closing and current.endswith(closing):
            current = current[1:-1].strip()
    return current
