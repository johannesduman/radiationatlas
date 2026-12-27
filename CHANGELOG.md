# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- First public version: world map with 30-day comparison, station pages, place
  search, explanations in English and German.
- Adapters for BfS, STUK/FMI, Health Canada, EPA RadNet, Taiwan NSC and Safecast.
- Docker Compose setup with PostGIS, FastAPI and Caddy.
- Floating GitHub link and creator chat widget with browser-cached history
  (`localStorage`), live Telegram sync (Forum Topics per inquiry + `/away`,
  `/online`, `/status`, `/close`), and automatic email fallback during quiet
  hours, away mode, or unanswered timeouts.
