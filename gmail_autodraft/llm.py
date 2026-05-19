"""LLM reply generation."""

from __future__ import annotations

from openai import OpenAI

from .config import Settings
from .draft_decision import SKIP_DRAFT
from .mail_utils import IncomingMail, build_user_prompt


def generate_reply(client: OpenAI, settings: Settings, mail: IncomingMail) -> str:
    response = client.responses.create(
        model=settings.model,
        temperature=settings.temperature,
        instructions=settings.system_prompt,
        input=build_user_prompt(mail, timezone_name=settings.local_timezone),
    )
    return response.output_text.strip()
