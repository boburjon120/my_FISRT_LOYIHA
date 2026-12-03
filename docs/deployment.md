# Deployment

## Requirements

- A Linux server with Docker and Docker Compose v2.
- A domain name with HTTPS. Telegram opens Mini Apps only over HTTPS.
- A bot created with @BotFather.

## Steps

1. Get the code onto the server and create `.env`:

   ```bash
   cp .env.example .env
   ```

   Fill in `BOT_TOKEN`, `BOT_USERNAME`, `ADMIN_IDS`, `POSTGRES_PASSWORD`, which must be long and random (for example `openssl rand -hex 24`), and `WEBAPP_URL=https://your-domain`.
2. Start the stack:

   ```bash
   docker compose up -d --build
   ```

   The `migrate` service runs `alembic upgrade head` before `api` and `bot` start.
3. Put HTTPS in front of the `frontend` container (port `HTTP_PORT`, 8080 by default). For example, with Caddy:

   ```
   your-domain {
       reverse_proxy 127.0.0.1:8080
   }
   ```

   Restrict the published port to localhost, or firewall it, so that only the proxy can reach it.
4. In @BotFather:
   - *Bot Settings → Configure Mini App → Enable Mini App*, then set `https://your-domain`;
   - optionally *Menu Button*, pointing at the same URL.
5. Check that it works:
   - `https://your-domain/api/health` returns `{"status":"ok"}`;
   - `/start` in the bot shows the language picker;
   - `docker compose logs -f bot api` shows no errors.

The bot registers its command lists in uz, ru and en at startup.

## Updating

```bash
git pull
```

```bash
docker compose up -d --build
```

The migrate job applies any new migrations before the app containers restart.

## Backups

- `scripts/backup_db.sh` writes `backups/qorbobo_<UTC timestamp>.dump` (`pg_dump` custom format) and keeps the newest `KEEP` dumps (14 by default). Run it daily from cron:

  ```
  15 3 * * * cd /srv/qorbobo && scripts/backup_db.sh >> backups/backup.log 2>&1
  ```

- Copy `backups/` off the server too, for example with `rclone` to object storage. A backup stored on the same disk is not a backup.
- `scripts/restore_db.sh <file>` stops api and bot, restores with `pg_restore --clean`, then starts them again. Practise a restore on a staging copy before you need it.
- Redis holds only short-lived bot conversation state. It does not need backups.

## Operations notes

- Logs: `docker compose logs -f api bot`. Unhandled bot errors are logged with the update ID, and the user gets a localized "something went wrong" message.
- If a user blocks the bot, the bot marks them `bot_blocked` and skips future notifications to them.
- Several API replicas: move rate limiting to Redis first (see [architecture.md](architecture.md#scaling)).
- Run exactly **one** bot process while long polling is used.
