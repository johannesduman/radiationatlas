"""
Mailer — versendet Alarm-Mails ueber SMTP.

Anwendungsfall: der Persister meldet je Lauf alle NEUEN
rejected_outlier-Messungen per Mail (Schwelle 50 µSv/h).

Sicherheit:
- Empfaenger sind NUR die in RADAR_ALERT_RECIPIENTS genannten Adressen.
  sende_mail() verweigert jeden anderen Empfaenger mit ValueError, vor
  jeglichem SMTP-Kontakt.
- Absender/Login liegt in den Umgebungsvariablen RADAR_SMTP_* (siehe
  app/config.py) — Zugangsdaten nie im Code/Repo.
- Ohne SMTP-Konfiguration oder Empfaenger (Tests/DEV) wird nichts gesendet
  und kein Fehler geworfen (disabled-Modus).
- Fire-and-forget: SMTP-Fehler werden geloggt, der Ingest bricht nie wegen
  einer Mail ab.
"""

import logging
import smtplib
from email.message import EmailMessage
from email.utils import formatdate
from typing import List

from app.config import settings

logger = logging.getLogger(__name__)


def erlaubte_empfaenger() -> List[str]:
    """Adressen aus RADAR_ALERT_RECIPIENTS (durch Komma getrennt)."""
    return [a.strip() for a in settings.alert_recipients.split(",") if a.strip()]


def _smtp_konfiguriert() -> bool:
    """True wenn Host + User + Passwort gesetzt sind (sonst disabled-Modus)."""
    return bool(
        settings.smtp_host and settings.smtp_user and settings.smtp_password
    )


def _pruefe_empfaenger(empfaenger: str) -> None:
    """Laesst nur erlaubte Empfaenger zu — vor jedem SMTP-Kontakt."""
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
    """Sendet eine Plaintext-UTF-8-Mail ueber SMTP (implizites TLS, kein STARTTLS).

    Rueckgabe: True bei Versand, False im disabled-Modus (keine SMTP-Config)
    oder bei SMTP-Fehler (der wird geloggt). Nie fatal fuer den Aufrufer.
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
    msg["From"] = settings.smtp_user  # Absender = Postfach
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
    """Alarm ueber neue rejected_outlier-Messungen eines Ingest-Laufs.

    eintraege: Liste von dicts mit Schluesseln station, zeitstempel,
    rohwert, roheinheit, wert_usvh (siehe persister._alarmiere_outlier).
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
