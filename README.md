# RadiationAtlas

Self-hosted map of environmental radiation readings from public monitoring networks, compared with what is usual at each place.

[![CI](https://github.com/johannesduman/radiationatlas/actions/workflows/ci.yml/badge.svg)](https://github.com/johannesduman/radiationatlas/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/johannesduman/radiationatlas/badge)](https://scorecard.dev/viewer/?uri=github.com/johannesduman/radiationatlas)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

![RadiationAtlas logo: Environmental radiation, compared with what is usual at each place](frontend/public/og.png)

> **Not a warning service.** Readings are provisional and can be wrong. In an
> emergency, follow the authorities in your country.

![Map of Germany with stations grouped into hexagons, coloured by current reading](docs/screenshots/map-light.png)

| Dark theme | Explanations for non-experts |
|---|---|
| ![The same map of Germany in the dark theme](docs/screenshots/map-dark.png) | ![Page "Understanding radiation"](docs/screenshots/explainer.png) |

<sub>Screenshots of a local instance with public data of 27 December 2026: BfS (dl-de/by-2-0), STUK (CC BY 4.0), Health Canada (Open Government Licence – Canada), Safecast (CC0). Base map © OpenStreetMap contributors, Protomaps. A fresh instance has no 30-day median yet, so the map shows current readings.</sub>

## What it does

- Fetches open radiation data every hour (EPA RadNet every six hours) and converts it to one unit (µSv/h).
- Compares each reading with the station's own 30-day median, because normal
  background radiation differs from place to place.
- Shows stations on a world map, with 30-day history, place search and
  explanations for non-experts, in English and German.
- Flags readings above 50 µSv/h as unusual and keeps them out of the baseline.
- Runs without cookies, trackers or third-party requests in the browser. Map
  tiles and fonts are self-hosted.
- Includes a floating GitHub link and optional direct creator chat (cached in
  `localStorage`, synced to Telegram with one Forum Topic per inquiry, and
  automatic email fallback during quiet hours, away mode, or reply timeouts).

## Data sources

| Source | Region | Licence |
|---|---|---|
| BfS ODL | Germany | dl-de/by-2-0 |
| STUK / FMI | Finland | CC BY 4.0 |
| Health Canada FPS | Canada | Open Government Licence – Canada |
| EPA RadNet | USA | Public domain |
| Nuclear Safety Commission | Taiwan | OGDL 1.0 |
| Safecast (mostly counts per minute, shown separately) | Worldwide | CC0 |

[`sources/sources.yaml`](sources/sources.yaml) lists every source we looked at,
including those that are not used because their licence is unclear. This
repository contains no measurement data. All [test fixtures](fixtures/README.md)
are invented.

## Quick start

You need Node.js 22. This starts the interface with invented sample data and no backend:

```sh
git clone https://github.com/johannesduman/radiationatlas.git
cd radiationatlas/frontend
npm ci
npm run dev
```

The base map stays empty until you add a map file. To run the full stack with
live data, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Structure

| Folder | Content |
|---|---|
| `backend/` | Python, FastAPI, PostGIS: adapters, checks, API, creator chat |
| `frontend/` | React, TypeScript, Vite, MapLibre GL JS |
| `sources/` | Register of data sources with licences |
| `fixtures/` | Invented test data |
| `docs/` | Deployment guide, screenshots and social preview |
| `scripts/` | Database backup and EPA station register scripts |
| `hinweis/`, `tools/` | Notice banner |

Code comments are in English, many identifiers are in German.

## Tests

```sh
(cd backend && pip install -r requirements.txt && python -m pytest tests -q)
(cd frontend && npm ci && npx tsc --noEmit && npm test)
(cd frontend && npx playwright install chromium && npm run test:e2e)
```

## Contributing

Bug reports, translations and code are welcome, in English or German. Please read
the [contributing guide](https://github.com/johannesduman/.github/blob/main/CONTRIBUTING.md).
New data sources need a licence that clearly allows reuse. Report security issues
through the repository's **Security** tab.

To block commits that contain secrets: `pip install pre-commit && pre-commit install`

## Licence

- Code: [Apache License 2.0](LICENSE)
- Our own explanatory texts: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Place names, fonts, map data and libraries: licences of their owners, see
  [NOTICE](NOTICE) and [third-party-notices.txt](frontend/public/third-party-notices.txt)
- The project name and logo are not covered by these licences.

Parts of the code were written with AI assistance. The project is not affiliated
with any of the authorities or networks named above.

Legal notice (Impressum): <https://radiationatlas.org/legal-notice>
