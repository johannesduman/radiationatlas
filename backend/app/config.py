"""
Configuration via pydantic-settings.

All values can be set via environment variables.
DB_DSN points to PostGIS; adapter intervals have
sensible default values.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database — PostGIS DSN. Default is empty; must be set
    # for live operation.
    db_dsn: str = ""

    # Adapter configuration
    adapter_default_intervall_sec: int = 3600
    adapter_default_timeout_sec: int = 30
    adapter_default_retry: int = 3
    adapter_circuit_breaker_threshold: int = 5

    # Source keys (placeholders — no real secrets here)
    safecast_api_key: str = ""
    openradiation_api_key: str = ""

    # Path to sources.yaml. Set in the container via volume + RADAR_SOURCES_YAML_PATH
    # (e.g. /sources/sources.yaml). Empty → heuristic in the seeder.
    sources_yaml_path: str = ""

    # Raw data archive: every source fetch is stored gzip-compressed
    # under <dir>/<source_id>/<YYYY-MM-DD>/<HHMMSS>Z_<source>.<ext>.gz
    # — append-only, no deletion. This makes it possible to trace received
    # raw data over time and to reconstruct it when the parser logic
    # changes. Empty (tests/DEV) → no archive (BaseAdapter.archiver=None).
    raw_archive_dir: str = ""

    # SMTP for alarm mails. Credentials only via .env, never in the repo.
    # Without host, user or password → mailer in disabled mode.
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    # Allowed recipients, separated by commas; the first one receives the alarms.
    alert_recipients: str = ""

    # Creator chat (Telegram bot sync + email fallback during quiet hours/away/timeout).
    telegram_bot_token: str = ""
    telegram_owner_chat_id: str = ""
    chat_timezone: str = "Europe/Berlin"
    chat_quiet_start_hour: int = 22
    chat_quiet_end_hour: int = 8
    chat_reply_timeout_sec: int = 600
    # Optional dedicated recipient for chat fallback emails; defaults to first alert_recipients entry.
    chat_fallback_email: str = ""

    model_config = {"env_prefix": "RADAR_", "env_file": ".env"}


settings = Settings()
