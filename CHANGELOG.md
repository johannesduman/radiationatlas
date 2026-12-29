# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-29

### Added

- Legal notice names the direct chat as second contact option and opens it.
- Chats are deleted automatically 12 months after the last contact.
- Footer notice and privacy policy text on server logs (anonymised, 14 days).

### Changed

- The site is public by default; password protection is optional. **If you rely
  on it, add the `basic_auth` block from the top of the `Caddyfile` before you
  upgrade.**
- Updated dependencies, among them MapLibre GL JS 6.23.1 (map rendering fixes).

### Security

- Starlette 1.11.2 (stricter route matching), PyYAML 6.0.5 (CVE-2026-142207) and
  OpenTelemetry API 1.46.2 (bounded baggage header parsing).

### Fixed

- `/api/v1/health` and `/api/v1/status` answer `HEAD` requests, so uptime
  monitors work.

## [0.1.0] - 2026-12-27

### Added

- First public version: world map with 30-day comparison, station pages, place
  search, explanations in English and German.
- Adapters for BfS, STUK/FMI, Health Canada, EPA RadNet, Taiwan NSC and Safecast.
- Docker Compose setup with PostGIS, FastAPI and Caddy.
- Floating GitHub link and creator chat widget with browser-cached history
  (`localStorage`), live Telegram sync (Forum Topics per inquiry + `/away`,
  `/online`, `/status`, `/close`), and automatic email fallback during quiet
  hours, away mode, or unanswered timeouts.

[Unreleased]: https://github.com/johannesduman/radiationatlas/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/johannesduman/radiationatlas/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/johannesduman/radiationatlas/releases/tag/v0.1.0
