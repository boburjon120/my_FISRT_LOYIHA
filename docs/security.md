# Security

## Identity: never trust the client

- The Mini App sends Telegram's raw `initData` in `Authorization: tma <initData>`. The API checks it in `app/utils/telegram_auth.py`:
  - secret = HMAC-SHA256(key=`"WebAppData"`, msg=bot token);
  - the expected hash is HMAC-SHA256 of the sorted `key=value` lines;
  - the two hashes are compared in constant time;
  - `auth_date` must be newer than `INIT_DATA_TTL_SECONDS` (24 h by default).
- The user ID always comes from the validated `initData`. No endpoint accepts a user ID from the request body or the query string.
- In the bot, the user comes from `from_user`, which Telegram supplies.

## Secrets

- The bot token, database password and other secrets live only in `.env`. That file is git-ignored; only `.env.example`, with placeholders, is committed.
- The frontend bundle contains no secrets. `VITE_*` variables hold only the API base URL and the bot username.
- No token is stored in the database.
- The Docker image runs as a non-root user and does not contain `.env` (`.dockerignore`).

## Authorization and privacy rules

- Tree greetings: only the tree owner can list them (API returns 403 otherwise).
- Quiz results: only the quiz owner can see them. Correct answers are never sent to the client; scoring happens on the server.
- Anonymous gifts: the sender's identity is never included in any response or notification to the recipient. Tests cover this.
- Gift claim by link is one atomic `UPDATE … WHERE recipient_id IS NULL`, so two people opening the link at the same time cannot both receive it. The sender cannot claim their own gift.
- Admin endpoints require the user to be in `ADMIN_IDS` or in the `admins` table.
- Users can delete all their data (`DELETE /api/me` or Profile → Delete). Cascading foreign keys remove everything they own.

## Abuse limits

- API: per-user sliding-window limit on write requests (`RATE_LIMIT_PER_MINUTE`).
- Bot: per-user throttle on messages and button presses (`BOT_RATE_LIMIT_PER_10S`).
- Daily caps: 30 gifts and 40 greeting cards per user.
- Max 3 greetings per visitor per tree, and one decoration each.
- Referral anti-fraud:
  - only users created by that `/start` count;
  - self-referrals are rejected;
  - a unique constraint on `referred_id` allows one referrer per user;
  - the token must belong to an existing user.
- Banned users (`is_banned`) are rejected by the bot middleware and the API dependency.

## Input handling

- All API bodies go through Pydantic models with length limits and enums.
- Free text is trimmed and length-limited (`clean_text`).
- Free text is HTML-escaped before it is sent in bot messages, which use `parse_mode=HTML`.
- React escapes everything it renders. No `dangerouslySetInnerHTML` is used.
- Deep-link payloads must match `^(tree|quiz|gift|ref)_[A-Za-z0-9]{6,32}$`.
- Text drawn onto images is filtered to glyphs the fonts support.

## Known gaps

- Rate limits are per process (in-memory). Move them to Redis before running several replicas.
- There is no CAPTCHA or other bot-farm detection beyond the referral rules.
- nginx sets basic security headers. A strict Content-Security-Policy has not been added yet, because Telegram's script and the API origin need to be allowlisted for each deployment.
