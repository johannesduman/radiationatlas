# Deployment

Runs with Docker Compose on a small Linux server (2 GB RAM is enough).

## First start

1. Point the DNS records of your domain and `www.` to the server. Open ports 80 and 443.
2. Copy `.env.example` to `.env` and fill it in.
3. Create the password hash and put it into `.env` in single quotes:

   ```sh
   docker run --rm -it caddy:2-alpine caddy hash-password
   ```

   To run a public site without a password, delete the `basic_auth` block in the `Caddyfile`.
4. Put the base map into `pmtiles/protomaps.pmtiles` (about 1.5 GB, needs the
   [pmtiles CLI](https://docs.protomaps.com/pmtiles/cli)):

   ```sh
   mkdir -p pmtiles
   pmtiles extract https://data.source.coop/protomaps/openstreetmap/v4.pmtiles \
     pmtiles/protomaps.pmtiles --maxzoom=9
   ```
5. Start the database and apply the migrations in order:

   ```sh
   docker compose up -d --wait db
   until docker compose exec -T db sh -c \
     'pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'; do sleep 1; done
   for f in backend/migrations/versions/*.sql; do
     docker compose exec -T db sh -c \
       'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$f" || break
   done
   ```

   If a file fails, fix the cause and start again with an empty database.
6. Start everything: `docker compose up -d --build`

The backend loads `sources/sources.yaml` at startup and then fetches the active
sources every hour (EPA RadNet every six hours).

## Health checks

- `/api/v1/health`: site and backend are running.
- `/api/v1/status`: 200 if every active source delivered in time, otherwise 503.

## Backup

`scripts/backup-db.sh` writes a compressed database dump to `backups/` and keeps
7 daily and 4 weekly files. Run it from cron. The raw response archive
(`raw-archive/`) is not included.

## Notice banner

`tools/hinweis` switches a site-wide banner on or off without a new deployment.
Copy a template from `hinweis/vorlagen/`, replace everything in square brackets, then:

```sh
export RA_SSH_HOST=user@example.org
tools/hinweis an /tmp/hinweis.json   # check, confirm, switch on
tools/hinweis aus                    # switch off
```

## Before you publish your own instance

- Review the legal notice and privacy policy (`frontend/src/content/datenschutz.*.html`).
  They describe one specific setup under German law and are not legal advice.
- Replace `radiationatlas.org` in `frontend/index.html`, `frontend/public/robots.txt`,
  `frontend/scripts/vorab.mjs` and `frontend/src/entry-server.tsx`.
- Use your own name and logo. Both are excluded from the licence.
