# Engineering decisions

Short records of choices that are not obvious from the code.

1. **Localization files live in `backend/app/localization/`, not `backend/localization/`.**
   The specification suggested a top-level `backend/localization/` folder. The files are kept inside the `app` package so that they are part of the importable package, located with `Path(__file__)`, and copied into the Docker image together with the code. Separately, the Mini App has its own `frontend/src/locales/`, because the UI and the bot use different strings.

2. **One shared service layer** for the bot and the API (see [architecture.md](architecture.md)), so that limits and privacy rules cannot drift between the two interfaces.

3. **Public tokens instead of IDs.** Each shareable object has a 12-character token from `secrets`, using an alphabet without look-alike characters (0/O, 1/l/I). The links are short enough for deep links, and the object count cannot be enumerated.

4. **Leaderboards computed from source tables** rather than kept as counters. This is always consistent, and deleting a user automatically removes their contribution. The cost is query time, which is acceptable at the expected scale and can be cached later.

5. **Referrals count only for brand-new users.** A `ref_` link opened by someone who already existed is ignored. Together with the unique `referred_id` constraint and the self-referral check, this makes inflating the referral leaderboard hard.

6. **Gift by link: first claimer wins**, using one atomic conditional `UPDATE`. A gift sent to `@username` is delivered directly if that user has already started the bot; otherwise the sender gets a link.

7. **Images are rendered on demand** with Pillow in a worker thread and are not stored. This avoids file storage and stale images, at the cost of CPU per request. Caching can be added if needed.

8. **DejaVu fonts** cover Latin (including the Uzbek oʻ/gʻ letters) and Cyrillic. Colour emoji cannot be drawn by Pillow with these fonts, so emoji are stripped from text drawn on images (`renderable()`). They still appear in chat and in the Mini App.

9. **Long polling for the bot.** It is simpler to run (no public webhook endpoint or certificate for the bot), and the throughput is enough for one process. Webhook mode is listed as future work.

10. **No router library in the Mini App.** Five tabs plus deep-link entry points are simple enough for state in `App`, and this keeps the bundle small.

11. **Prediction content is seeded into the DB** from `content/predictions.json` at startup, idempotently. This lets users' "last prediction" be a foreign key and keeps the "no immediate repeat" rule in SQL.
