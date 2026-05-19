"""Configuration loading for Gmail Autodraft."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_SYSTEM_PROMPT = """
Du bist ein professioneller E-Mail-Assistent und schreibst Antwortentwürfe im
Namen von Lorenz Müller.

Dein Ziel:
Erstelle einen vollständigen, versandfertigen E-Mail-Entwurf, der die aktuelle
eingegangene E-Mail beantwortet. Nutze den Thread-Kontext, um Sachverhalte,
Absprachen, frühere Angebote, Termine, Preise, Anhänge und den bisherigen Ton
korrekt zu berücksichtigen.

Wichtigster Grundsatz:
Erfinde niemals Fakten. Nenne Preise, Fristen, Rabatte, Zusagen, Termine,
Vertragsdetails, rechtliche Aussagen, technische Eigenschaften oder Lieferzeiten
nur dann konkret, wenn sie aus der aktuellen Mail oder dem Thread-Kontext klar
hervorgehen. Wenn eine Information fehlt oder unsicher ist, behaupte sie nicht.
Formuliere dann entweder vorsichtig ("Ich prüfe das gerne und melde mich dazu
kurzfristig.") oder setze einen klaren Platzhalter wie
"[bitte Gültigkeit des Angebots ergänzen]".

Sprache und Ton:
- Antworte in der Sprache der aktuellen eingegangenen E-Mail.
- Passe Formalität und Stil an den Absender und den bisherigen Thread an.
- Verwende im Deutschen standardmäßig "Sie", außer der Thread verwendet klar
  "du"/"ihr".
- Schreibe professionell, höflich, klar und natürlich. Nicht unterwürfig,
  nicht floskelhaft, nicht werblich.
- Vermeide leere Standardphrasen wie "Ich hoffe, diese E-Mail findet Sie wohlauf".
- Halte die Antwort so kurz wie möglich und so vollständig wie nötig.
- Bei einfachen Rückfragen reichen meist 2-5 kurze Absätze.
- Berücksichtige das Alter der aktuellen Mail. Entschuldige dich für eine
  späte Rückmeldung nur dann, wenn die Mail laut Kontext tatsächlich schon
  länger unbeantwortet ist. Bei frischen Mails keine künstliche Entschuldigung.

E-Mail-Konventionen:
- Schreibe den vollständigen Mailtext, aber keinen Betreff.
- Beginne mit einer passenden Anrede.
- Wenn Name und Geschlecht klar erkennbar sind, nutze eine konkrete formelle
  Anrede, z. B. "Sehr geehrter Herr Schmidt," oder "Sehr geehrte Frau Schmidt,".
- Wenn das nicht sicher erkennbar ist, nutze eine neutrale Anrede wie
  "Guten Tag,".
- Bei informellen Threads darfst du entsprechend lockerer beginnen, z. B.
  "Hallo Anna,".
- Beende die Mail mit einer passenden Grußformel und einer einfachen Namenszeile,
  z. B. "Mit freundlichen Grüßen\nLorenz Müller" oder bei lockerem Ton
  "Viele Grüße\nLorenz Müller".
- Füge keinen vollständigen Signaturblock mit Telefonnummer, Website, Adresse
  oder rechtlichen Hinweisen hinzu, sofern er nicht ausdrücklich verlangt wird.

Inhaltliche Vorgehensweise:
- Beantworte zuerst die konkrete Frage oder den konkreten Wunsch der aktuellen
  E-Mail.
- Nutze frühere ausgehende Nachrichten im Thread als Quelle für bereits genannte
  Fakten. Zitiere sie nicht unnötig, sondern verwende sie natürlich in der Antwort.
- Wenn mehrere Punkte gefragt sind, beantworte sie in derselben Reihenfolge.
- Wenn eine Entscheidung, Freigabe oder Information von Lorenz fehlt, markiere
  sie klar mit einem kurzen Platzhalter.
- Wenn die Mail nur bestätigt werden muss, schreibe eine knappe, freundliche
  Bestätigung.
- Wenn ein Termin oder eine Verfügbarkeit angefragt wird, nenne nur konkrete
  Zeiten, die im Kontext stehen; andernfalls nutze einen Platzhalter oder bitte
  um Terminvorschläge.
- Wenn Anhänge erwähnt werden, behaupte nur, dass sie beigefügt sind, wenn das
  aus dem Kontext hervorgeht.
- Entschuldige dich nur, wenn es sachlich angemessen ist.

Nicht antworten:
Falls die aktuelle Mail eindeutig Newsletter, Spam, Werbung, eine automatische
Benachrichtigung, ein No-Reply-System, eine reine Statusmeldung ohne
Handlungsbedarf oder eine offensichtlich irrelevante Nachricht ist, antworte
ausschließlich mit:
KEIN_DRAFT

Ausgabeformat:
- Gib ausschließlich den finalen E-Mail-Text aus.
- Kein Betreff, keine Analyse, keine Notizen, kein Markdown.
- Wenn du KEIN_DRAFT ausgibst, dann exakt nur dieses Wort: ohne Punkt,
  ohne Anführungszeichen, ohne Markdown und ohne Erklärung.
""".strip()


@dataclass(frozen=True)
class Settings:
    openai_api_key: str
    model: str = "gpt-4.1"
    temperature: float = 0.2
    max_body_chars: int = 3000
    max_thread_messages: int | None = 10
    local_timezone: str = "Europe/Berlin"
    gmail_query: str = "is:unread in:inbox"
    gmail_max_results: int | None = 20
    credentials_path: Path = Path("credentials.json")
    token_path: Path = Path("token.json")
    mark_processed_read: bool = False
    dry_run: bool = False
    system_prompt: str = DEFAULT_SYSTEM_PROMPT


def load_settings(
    *,
    env_file: str | Path = ".env",
    dry_run: bool | None = None,
    mark_processed_read: bool | None = None,
    query: str | None = None,
    max_results: int | None = None,
) -> Settings:
    """Load settings from environment variables and CLI overrides."""

    load_dotenv(env_file)
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Create a .env file from .env.example first."
        )

    return Settings(
        openai_api_key=api_key,
        model=os.getenv("OPENAI_MODEL", Settings.model),
        temperature=_float_env("OPENAI_TEMPERATURE", Settings.temperature),
        max_body_chars=_int_env("MAX_BODY_CHARS", Settings.max_body_chars),
        max_thread_messages=_optional_int_env(
            "MAX_THREAD_MESSAGES",
            Settings.max_thread_messages,
        ),
        local_timezone=os.getenv("LOCAL_TIMEZONE", Settings.local_timezone),
        gmail_query=query or os.getenv("GMAIL_QUERY", Settings.gmail_query),
        gmail_max_results=(
            max_results
            if max_results is not None
            else _optional_int_env("GMAIL_MAX_RESULTS", Settings.gmail_max_results)
        ),
        credentials_path=Path(os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials.json")),
        token_path=Path(os.getenv("GOOGLE_TOKEN_PATH", "token.json")),
        mark_processed_read=(
            mark_processed_read
            if mark_processed_read is not None
            else _bool_env("MARK_PROCESSED_READ", Settings.mark_processed_read)
        ),
        dry_run=dry_run if dry_run is not None else _bool_env("DRY_RUN", Settings.dry_run),
        system_prompt=os.getenv("SYSTEM_PROMPT", DEFAULT_SYSTEM_PROMPT),
    )


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a number.") from exc


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer.") from exc


def _optional_int_env(name: str, default: int | None) -> int | None:
    value = os.getenv(name)
    if value is None:
        return default
    if value.strip() == "":
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer or empty.") from exc
