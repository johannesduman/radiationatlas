# Deployment

Runs with Docker Compose on a small Linux server (2 GB RAM is enough).

## First start

1. Point the DNS records of your domain and `www.` to the server. Open ports 80 and 443.
2. Copy `.env.example` to `.env` and fill it in.
3. Optional password protection: add the `basic_auth` block described at the top of the
   `Caddyfile`, create the hash and put it into `.env` in single quotes:

   ```sh
   docker run --rm -it caddy:2-alpine caddy hash-password
   ```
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

Both endpoints answer `GET` and `HEAD`.

- `/api/v1/health`: site and backend are running.
- `/api/v1/status`: 200 if every active source delivered in time, otherwise 503.
- `/api/v1/chat/status`: creator chat availability (`online`, `quiet_hours`,
  `away`, or `email_only`) and email fallback readiness.

## Creator chat (Telegram & email fallback)

The floating bottom-right corner shows a GitHub link (`VITE_GITHUB_URL`) and a
direct chat window. Visitor messages are cached locally in the browser
(`localStorage`, key `ra-chat-v1`) and stored in PostgreSQL (`0007_chat.sql`,
`0008_chat_topics.sql`). The backend deletes chats 12 months after the last
contact.

### Telegram setup (recommended: one Topic per inquiry)

1. Create a bot with `@BotFather` and put its token into
   `RADAR_TELEGRAM_BOT_TOKEN` in `.env`.
2. Create a private Telegram group with only yourself and your bot.
3. Open group settings, enable **Topics**, and promote the bot to **Admin**
   with **Manage Topics** permission.
4. Send a test message in the group, then fetch its negative `-100…` ID:

   ```sh
   curl -s "https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates"
   ```

5. Set `RADAR_TELEGRAM_OWNER_CHAT_ID` to that negative `-100…` ID. Every new
   visitor session automatically opens its own Forum Topic; write directly
   inside a topic to reply to that visitor. *(Using a positive private chat ID
   works too and routes replies via Telegram Reply or `#<code> <message>`.)*

The backend uses outbound Telegram long-polling (`getUpdates`), so it works
behind a password (`basic_auth`) without exposing a public webhook.

### Owner commands & automatic email fallback

- `/away [reason]` — route incoming messages straight to email and notify visitors.
- `/online` — return to live Telegram mode (outside quiet hours).
- `/status` — display current mode, quiet hours, email readiness, and open chats.
- `/close` — close/archive the current visitor Topic.
- `/help` — show available commands.

During quiet hours (`RADAR_CHAT_QUIET_START_HOUR`–`RADAR_CHAT_QUIET_END_HOUR`,
default `22`–`8` in `RADAR_CHAT_TIMEZONE=Europe/Berlin`), while `/away` is set,
or if no Telegram reply arrives within `RADAR_CHAT_REPLY_TIMEOUT_SEC` (default
`600` seconds = 10 minutes), the backend forwards the inquiry by SMTP email to
`RADAR_CHAT_FALLBACK_EMAIL` (defaulting to the first `RADAR_ALERT_RECIPIENTS`
entry) and adds an explanatory notice in the visitor's chat window. If a visitor
adds their email address after sending a message, the backend sends a follow-up
email with the updated `Reply-To` address and posts the address in the Telegram
Topic.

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
- The privacy policy promises anonymised access logs that are deleted after 14
  days. This setup writes no access log and limits Docker logs by size only
  (3 × 10 MB per service). Set up what your text promises, or change the text.
- Replace `radiationatlas.org` in `frontend/index.html`, `frontend/public/robots.txt`,
  `frontend/scripts/vorab.mjs` and `frontend/src/entry-server.tsx`.
- Set `VITE_GITHUB_URL` in `.env` and update the repository links in
  `frontend/src/components/CreatorCorner.tsx` and `frontend/src/i18n/locales/*.ts`.
- Use your own name and logo. Both are excluded from the licence.
