"""
Tests fuer den Alarm-Mailer (app/ingest/mailer.py).

Geprueft ohne echtes SMTP:
- Nur Empfaenger aus RADAR_ALERT_RECIPIENTS, alles andere ValueError.
- Disabled-Modus ohne SMTP-Konfiguration: kein Fehler, kein Versand.
- sende_outlier_alarm: leere Liste → kein Versand; Aufbau der Mail bleibt
  der Funktion ueberlassen (SMTP-Stub prueft From/To/Betreff).
"""

import pytest

from app.ingest import mailer


@pytest.fixture(autouse=True)
def _empfaenger(monkeypatch):
    monkeypatch.setattr(mailer.settings, "alert_recipients", "alerts@example.org, ops@example.org")
    monkeypatch.setattr(mailer.settings, "smtp_host", "smtp.example.org")
    monkeypatch.setattr(mailer.settings, "smtp_user", "alerts@example.org")


def test_erlaubte_empfaenger_aus_konfiguration():
    assert mailer.erlaubte_empfaenger() == ["alerts@example.org", "ops@example.org"]


def test_outlier_alarm_ohne_empfaenger_kein_versand(monkeypatch):
    """Ohne RADAR_ALERT_RECIPIENTS: kein Versand, kein Fehler."""
    monkeypatch.setattr(mailer.settings, "alert_recipients", "")
    monkeypatch.setattr(mailer, "sende_mail", lambda *a, **k: pytest.fail("darf nicht senden"))
    assert mailer.sende_outlier_alarm("bfs_odl", [{"station": "x", "wert_usvh": 60}]) is False


def test_nicht_freigegebener_empfaenger_wirft_valueerror():
    """Vor jedem SMTP-Kontakt: unbekannter Empfaenger → ValueError."""
    with pytest.raises(ValueError, match="nicht erlaubt"):
        mailer.sende_mail("Test", "Text", "fremd@example.com")


def test_disabled_modus_ohne_smtp_config(monkeypatch):
    """Ohne Passwort: sende_mail loggt nur und gibt False zurueck."""
    monkeypatch.setattr(mailer.settings, "smtp_password", "")
    ok = mailer.sende_mail("Betreff", "Text", "alerts@example.org")
    assert ok is False


def test_outlier_alarm_leere_liste_kein_versand(monkeypatch):
    """Leere Eintragsliste → False, kein SMTP-Kontakt."""
    called = []
    monkeypatch.setattr(mailer, "sende_mail", lambda *a, **k: called.append(a))
    assert mailer.sende_outlier_alarm("bfs_odl", []) is False
    assert called == []


def test_outlier_alarm_geht_an_ersten_empfaenger(monkeypatch):
    """Alarm geht an den ersten erlaubten Empfaenger."""
    gesendet = {}

    def fake_sende_mail(betreff, text, empfaenger):
        gesendet["betreff"] = betreff
        gesendet["text"] = text
        gesendet["empfaenger"] = empfaenger
        return True

    monkeypatch.setattr(mailer, "sende_mail", fake_sende_mail)
    ok = mailer.sende_outlier_alarm(
        "safecast",
        [{"station": "Safecast device 26", "zeitstempel": "2026-12-24T00:00:00Z",
          "rohwert": 9.99, "roheinheit": "µSv/h", "wert_usvh": 9.99}],
    )
    assert ok is True
    assert gesendet["empfaenger"] == "alerts@example.org"
    assert "safecast" in gesendet["betreff"]
    assert "9.99" in gesendet["text"]
    assert "Ungewöhnlicher Wert, manuell prüfen" in gesendet["text"]


def test_sende_mail_smtp_fehler_nicht_fatal(monkeypatch):
    """SMTPException wird abgefangen: Rueckgabe False statt Crash."""
    import smtplib

    class _Boom(smtplib.SMTPException):
        pass

    monkeypatch.setattr(mailer.settings, "smtp_password", "x")

    def _kaputt(*a, **k):
        raise _Boom("SMTP down")

    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", _kaputt)
    ok = mailer.sende_mail("Betreff", "Text", "alerts@example.org")
    assert ok is False
