"""
Mailer — sends alarm mails via SMTP.

Use case: per run, the persister reports all NEW
rejected_outlier measurements by mail (threshold 50 µSv/h).

Security:
- Recipients are ONLY the addresses listed in RADAR_ALERT_RECIPIENTS.
  sende_mail() refuses any other recipient with a ValueError, before
  any SMTP contact.
- Sender/login is in the environment variables RADAR_SMTP_* (see
  app/config.py) — credentials never in code/repo.
- Without SMTP configuration or recipients (tests/DEV), nothing is sent
  and no error is raised (disabled mode).
- Fire-and-forget: SMTP errors are logged, the ingest never aborts because
  of a mail.
"""

import logging
import smtplib
from email.message import EmailMessage
from email.utils import formatdate
from typing import List

from app.config import settings

logger = logging.getLogger(__name__)


def erlaubte_empfaenger() -> List[str]:
    """Addresses from RADAR_ALERT_RECIPIENTS (separated by commas)."""
    return [a.strip() for a in settings.alert_recipients.split(",") if a.strip()]


def _smtp_konfiguriert() -> bool:
    """True if host + user + password are set (otherwise disabled mode)."""
    return bool(
        settings.smtp_host and settings.smtp_user and settings.smtp_password
    )


def _pruefe_empfaenger(empfaenger: str) -> None:
    """Allows only permitted recipients — before any SMTP contact."""
    if empfaenger not in erlaubte_empfaenger():
        raise ValueError(
            f"Empfaenger {empfaenger!r} ist nicht erlaubt "
            f"(RADAR_ALERT_RECIPIENTS)."
        )


def sende_mail(
    betreff: str,
    text: str,
    empfaenger: str,
) -> bool:
    """Sends a plaintext UTF-8 mail via SMTP (implicit TLS, no STARTTLS).

    Returns: True when sent, False in disabled mode (no SMTP config)
    or on an SMTP error (which is logged). Never fatal for the caller.
    """
    _pruefe_empfaenger(empfaenger)

    if not _smtp_konfiguriert():
        logger.warning(
            "Mail an %s nicht gesendet (SMTP nicht konfiguriert): %s",
            empfaenger,
            betreff,
        )
        return False

    msg = EmailMessage()
    msg["From"] = settings.smtp_user  # Sender = mailbox
    msg["To"] = empfaenger
    msg["Subject"] = betreff
    msg["Date"] = formatdate(localtime=False, usegmt=True)
    msg.set_content(text, charset="utf-8")

    try:
        with smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=30
        ) as server:
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("Mail-Versand an %s fehlgeschlagen: %s", empfaenger, exc)
        return False

    logger.info("Alarm-Mail an %s gesendet: %s", empfaenger, betreff)
    return True


def sende_outlier_alarm(source_id: str, eintraege: List[dict]) -> bool:
    """Alarm about new rejected_outlier measurements of an ingest run.

    eintraege: list of dicts with the keys station, zeitstempel,
    rohwert, roheinheit, wert_usvh (see persister._alarmiere_outlier).
    """
    if not eintraege:
        return False

    empfaenger = erlaubte_empfaenger()
    if not empfaenger:
        logger.warning("Kein Alarm fuer %s: RADAR_ALERT_RECIPIENTS ist leer", source_id)
        return False

    zeilen = []
    for e in eintraege:
        wert = e.get("wert_usvh")
        wert_txt = f"{wert} µSv/h" if wert is not None else (
            f"{e.get('rohwert')} {e.get('roheinheit')} (keine µSv/h-Umrechnung)"
        )
        zeilen.append(
            f"- {e.get('station')} | {e.get('zeitstempel')} | {wert_txt}"
        )

    text = (
        f"Der Ingest der Quelle {source_id} hat "
        f"{len(eintraege)} neue Messwert(e) über 50 µSv/h als ungewöhnlich markiert "
        f"(rejected_outlier, Schwelle 50 µSv/h).\n"
        f"Die Werte sind gespeichert und werden auf der Karte mit dem Hinweis "
        f"„Ungewöhnlicher Wert, manuell prüfen“ angezeigt, aber aus der Basislinie "
        f"(Median/MAD) ausgeschlossen.\n\n"
        f"Station | Zeitstempel | Wert\n"
        + "\n".join(zeilen)
        + "\n\nManuelle Prüfung empfohlen."
    )
    betreff = f"[RadiationAtlas] Neue Ausreißer in Quelle {source_id} ({len(eintraege)})"
    return sende_mail(betreff, text, empfaenger[0])
