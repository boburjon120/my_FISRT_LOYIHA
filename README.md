# 🎄 QORBOBO 2027 — Sehrli Yangi yil do‘stlar bilan!

A New Year 2027 social platform for Telegram:

- a bot built with **aiogram 3**;
- a **Telegram Mini App** built with React, TypeScript and Vite;
- a **FastAPI** REST API on SQLAlchemy 2, Alembic and PostgreSQL.

Everything is available in Uzbek (default), Russian and English.

> Status: phases 1–5 of the plan are implemented and tested. Phase 6 (admin) is only partly done, and phase 7 (production deployment) is prepared but not deployed. See [Project status](#project-status) for the exact list.

## Features

| Module | Bot | Mini App |
|---|---|---|
| **Personal Christmas tree**: name, 10 questions, 6 themes, share link. Friends leave greetings (max 3 each), hang one decoration each (36 slots) and react. The owner gets notified; greetings are visible only to the owner. Rendered as a PNG. | ✅ | ✅ |
| **Friendship quiz**: 10 questions from a 14-question bank or custom ones, one attempt per friend, ranked results visible only to the owner. Correct answers never reach the client. | ✅ | ✅ |
| **Secret gifts**: 5 types, sent anonymously or named, by link (first claimer wins, atomically) or by `@username`. Includes an opening animation and a PNG card. Anonymous senders are never revealed. | ✅ | ✅ |
| **Greeting cards**: 8 Pillow templates, recipient name and custom text, 1080×1350 PNG. | ✅ | ✅ |
| **2027 predictions**: 7 categories, never the same prediction twice in a row, entertainment disclaimer, PNG card. | ✅ | ✅ |
| **Leaderboards**: invited friends, popular trees, greetings received, quiz scores and activity, each daily or all-time. | ✅ | ✅ |
| **Referrals**: `ref_` start links. Only brand-new users count, self-referrals are rejected, and each user can be referred once (enforced by a DB constraint). | ✅ | ✅ |
| **Group games**: `/trivia`, `/teams` + `/teamscore`, `/challenge`, `/winner` (fair draw using `secrets`), `/top`. | ✅ | — |
| **Profile**: display name, language, statistics, 9 achievements, invite link, **delete all my data**. | ✅ | ✅ |
| **Admin statistics** (users, activity, content totals) | — | ✅ (admins only) |

Deep links use `https://t.me/<bot>?start=tree_<token>` / `quiz_` / `gift_` / `ref_`. A new user first picks a language, then lands on the linked content. Tokens are 12-character random strings from `secrets`.

## Repository layout

```
backend/
  app/
    bot.py              # bot entry point: python -m app.bot
    main.py             # API entry point: uvicorn app.main:app
    config.py           # settings from environment / .env
    database/           # SQLAlchemy models, session, base
    services/           # business logic shared by the bot and the API
    handlers/           # aiogram routers (private chat + groups)
    keyboards/          # callback data factories and keyboard builders
    middlewares/        # DB session, user registration and i18n, throttling
    api/                # FastAPI routes, schemas, auth and rate-limit deps
    localization/       # uz.json, ru.json, en.json (bot + rendered images)
    content/            # quiz bank, predictions, group game content
    utils/              # initData validation, tokens, rate limiter, text helpers
  alembic/              # migrations
  Dockerfile
frontend/               # React + TypeScript Mini App (Vite), nginx config template
tests/                  # pytest suite: services, API, bot flows, i18n
scripts/                # backup / restore, dev initData signer
docs/                   # architecture, security, deployment, decisions
docker-compose.yml
.env.example
```

## Quick start with Docker

```bash
cp .env.example .env
```

Edit `.env`:

- `BOT_TOKEN`: the token from @BotFather.
- `BOT_USERNAME`
- `ADMIN_IDS`
- `POSTGRES_PASSWORD`
- `WEBAPP_URL`: the public HTTPS URL of the frontend.

Then start the stack:

```bash
docker compose up -d --build
```

This starts PostgreSQL, Redis, a one-shot `migrate` job (`alembic upgrade head`), the API, the bot (long polling) and the frontend. The frontend is nginx on `HTTP_PORT` (default 8080); it serves the Mini App and proxies `/api` to the API.

Telegram only opens Mini Apps over **HTTPS**. Put a TLS-terminating reverse proxy (Caddy, Traefik, nginx with Let's Encrypt, or a tunnel) in front of port 8080. Set that URL as `WEBAPP_URL` and in @BotFather (*Bot Settings → Configure Mini App*). See [docs/deployment.md](docs/deployment.md) for a VPS, or [docs/deploy-railway.md](docs/deploy-railway.md) (Uzbek) for a step-by-step Railway guide with a custom domain.

## Local development

PostgreSQL 16 must be running locally. SQLite also works for tests.

```bash
python -m venv .venv && source .venv/bin/activate
```

```bash
pip install -r backend/requirements-dev.txt
```

```bash
cp .env.example .env
```

In that `.env`, set `BOT_TOKEN`, `DATABASE_URL` and `ADMIN_IDS`. Then run the migrations, the API and the bot:

```bash
cd backend && alembic upgrade head
```

```bash
cd backend && uvicorn app.main:app --reload
```

```bash
cd backend && python -m app.bot
```

Run the frontend in a separate terminal. The Vite dev server proxies `/api` to `localhost:8000`.

```bash
cd frontend && npm install && npm run dev
```

The Mini App needs Telegram `initData`. To try it in a desktop browser, sign a test user with your local token and paste the result into a request. See `scripts/dev_initdata.py`:

```bash
cd backend && python ../scripts/dev_initdata.py --id 1001 --name Test --lang uz
```

API docs: <http://localhost:8000/api/docs>.

## Tests

```bash
pytest
```

The suite has 36 tests. By default they run on SQLite (aiosqlite). To run the same tests against PostgreSQL:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/qorbobo_test pytest
```

The tests cover:

- initData signature and expiry checks;
- token and deep-link parsing;
- all services: tree limits, quiz scoring and ranking, the gift claim race, anonymity, referral anti-fraud, prediction non-repetition, leaderboards and data deletion;
- every API route, including authorization and privacy checks;
- full bot conversations through a fake Telegram session (`dp.feed_update`).

Frontend type-check and build:

```bash
cd frontend && npm run build
```

## Bot commands

Private chat: `/start`, `/menu`, `/profile`, `/language`, `/help`, `/cancel`. Most features are also on the reply-keyboard main menu.

Groups: `/trivia`, `/teams`, `/teamscore`, `/challenge`, `/winner`, `/top`. Only the user who started a `/winner` draw or a `/teams` split, or a chat admin, can finish it.

## Project status

**Done and tested**

- Phase 1, foundation: config, database schema and migration, i18n, bot skeleton, middlewares.
- Phase 2: Christmas trees.
- Phase 3: friendship quiz and secret gifts.
- Phase 4: greeting cards, predictions, leaderboards, referrals, achievements, group games.
- Phase 5: Mini App covering trees, quizzes, gifts, cards, predictions, leaderboards, profile and data deletion. Verified end-to-end with two users in a headless browser against PostgreSQL.
- Docker images and Compose stack: built and run here. Migrations, API, nginx proxy and Cyrillic image rendering were verified. Backup and restore scripts were tested against it.

**Not done yet (phase 6, admin dashboard)**

Only read-only statistics exist (`GET /api/admin/stats`, shown in the Mini App to admins). These are **not implemented**:

- broadcast messages;
- advertisement management (the `advertisements` table exists but has no UI or API);
- premium plans (the `subscriptions` table exists, no payments);
- editing quiz questions and predictions from the UI (content currently lives in JSON files and the seeded `predictions` table);
- user ban management (an `is_banned` flag exists and is enforced, but there is no UI);
- system logs.

**Not done yet (phase 7, production)**

- No real deployment, domain or HTTPS.
- The bot uses long polling; webhook mode is not implemented.
- API rate limiting is in-memory per process. With several API replicas it should move to Redis. The bot already uses Redis for FSM state when `REDIS_URL` is set.
- No monitoring or alerting.

See [docs/](docs/) for architecture, security and deployment notes.
