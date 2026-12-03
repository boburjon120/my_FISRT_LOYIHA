# Architecture

```
 Telegram ──updates──▶ bot (aiogram, long polling) ─┐
                                                    ├──▶ services/ ──▶ PostgreSQL
 Mini App (React) ──HTTPS /api──▶ nginx ──▶ API ────┘        │
                                    (FastAPI)                └──▶ Pillow renderer (PNG)
                                         │
                                         └──▶ Bot API (notifications only, no polling)
```

## One service layer, two front doors

The business rules live in `backend/app/services/`: limits, privacy, anti-fraud, scoring and rendering. The bot handlers and the API routes are thin adapters that call it. A tree greeting sent from the bot and one sent from the Mini App therefore follow exactly the same rules. Services raise domain errors (`TreeError`, `QuizError`, `GiftError`, …) that carry a code. The bot translates the code into a chat message. The API returns it as HTTP 400 with `{"code", "message"}`, and the message is localized from the `X-Language` header.

The API sends owner notifications, such as "someone greeted your tree", with an aiogram `Bot` object that only *sends*, from FastAPI `BackgroundTasks`. Only the bot process polls for updates.

## Data model highlights

The schema is in `backend/app/database/models.py`, and migration `0001` creates it.

- `users` are keyed by `telegram_id`. The internal `id` is never accepted from clients.
- Trees, quizzes, gifts and greetings each have a random public `token` (12 characters, from `secrets`). Links and API paths use tokens, never sequential IDs.
- Database constraints enforce the important invariants, not only application code:
  - one decoration per visitor per tree;
  - one reaction per visitor per tree, which can be changed;
  - one quiz attempt per user per quiz;
  - a user can be referred only once, never by themselves;
  - one score row per group member.
- Every foreign key to `users` uses `ON DELETE CASCADE`, so deleting a user's data is one statement.
- Leaderboards are computed on read from the source tables (aggregations with indexed `created_at`) rather than kept in counters. Counters drift; queries do not. At large scale these queries can be cached or materialized (see [scaling](#scaling)).

## Bot

- Middleware order: DB session, user registration and language, throttling. Each update gets one `AsyncSession` and commits once at the end.
- Handlers receive a ready `_` translator, so they never look up the language themselves.
- FSM state uses `MemoryStorage` by default and `RedisStorage` when `REDIS_URL` is set. Docker Compose sets it.
- Main-menu buttons are matched in all three languages (`MenuButton` filter). FSM text handlers ignore menu texts, so tapping a menu button always escapes a wizard.
- A deep link opened by a brand-new user is stored in FSM while they choose a language, then replayed.

## API

- `Authorization: tma <initData>` is validated on every request (see [security.md](security.md)).
- Write endpoints are rate-limited per user.
- Images are served from `/api/.../image` endpoints that render on demand, in a worker thread so the event loop is not blocked. They are public by token, except that gift images are only available after the gift has been opened.

## Mini App

The app is React 18 with no router library. Five tabs live in `App` state, and deep links arrive through `start_param` or the `?tree=`, `?quiz=` and `?gift=` query parameters. It uses the official `telegram-web-app.js` for theme, haptics, sharing and dialogs. Translations are in `frontend/src/locales/*.json`. The production build is about 65 KB gzipped.

## Scaling

The current design targets a single API process and a single bot process. Before running several replicas:

1. Move the API rate limiter and the bot throttler to Redis. Both are in-memory now.
2. Switch the bot to webhook mode behind the same HTTPS proxy.
3. Cache leaderboard responses for 30–60 seconds, or move them to materialized views.
4. Cache rendered PNGs (for example by token plus `updated_at`) in a CDN or object storage.
