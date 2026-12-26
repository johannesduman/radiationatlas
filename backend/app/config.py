"""
Konfiguration ueber pydantic-settings.

Alle Werte koennen ueber Umgebungsvariablen gesetzt werden.
DB_DSN zeigt auf PostGIS; Adapter-Intervalle haben
sinnvolle Standardwerte.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Datenbank — PostGIS-DSN. Default ist leer; muss gesetzt werden
    # fuer Live-Betrieb.
    db_dsn: str = ""

    # Adapter-Konfiguration
    adapter_default_intervall_sec: int = 3600
    adapter_default_timeout_sec: int = 30
    adapter_default_retry: int = 3
    adapter_circuit_breaker_threshold: int = 5

    # Quellen-Schluessel (Platzhalter — keine echten Geheimnisse hier)
    safecast_api_key: str = ""
    openradiation_api_key: str = ""

    # Pfad zu sources.yaml. Im Container via Volume + RADAR_SOURCES_YAML_PATH
    # gesetzt (z. B. /sources/sources.yaml). Leer → Heuristik im Seeder.
    sources_yaml_path: str = ""

    # Rohdaten-Archiv: jeder Quellen-Abruf wird gzip-komprimiert
    # unter <dir>/<source_id>/<YYYY-MM-DD>/<HHMMSS>Z_<source>.<ext>.gz
    # gespeichert — append-only, keine Löschung. So lassen sich empfangene
    # Rohdaten im Zeitverlauf nachvollziehen und bei geänderter Parser-Logik
    # rekonstruieren. Leer (Tests/DEV) → kein Archiv (BaseAdapter.archiver=None).
    raw_archive_dir: str = ""

    # SMTP für Alarm-Mails. Zugangsdaten nur über .env, nie im Repo.
    # Ohne Host, Benutzer oder Passwort → Mailer im disabled-Modus.
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    # Erlaubte Empfaenger, durch Komma getrennt; der erste bekommt die Alarme.
    alert_recipients: str = ""

    model_config = {"env_prefix": "RADAR_", "env_file": ".env"}


settings = Settings()
