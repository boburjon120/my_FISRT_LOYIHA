"""Telegram bot entry point: `python -m app.bot` (long polling)."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats, ErrorEvent

from app.config import get_settings
from app.database.session import session_scope
from app.handlers import build_root_router
from app.localization import SUPPORTED_LANGUAGES, Translator, normalize_language
from app.middlewares import DbSessionMiddleware, ThrottlingMiddleware, UserMiddleware
from app.services.predictions import seed_predictions

log = logging.getLogger("qorbobo.bot")

PRIVATE_COMMANDS = {
    "uz": [("start", "Boshlash"), ("menu", "Asosiy menyu"), ("profile", "Profil"), ("language", "Til"), ("help", "Yordam"), ("cancel", "Bekor qilish")],
    "ru": [("start", "Начать"), ("menu", "Главное меню"), ("profile", "Профиль"), ("language", "Язык"), ("help", "Помощь"), ("cancel", "Отмена")],
    "en": [("start", "Start"), ("menu", "Main menu"), ("profile", "Profile"), ("language", "Language"), ("help", "Help"), ("cancel", "Cancel")],
}
GROUP_COMMANDS = {
    "uz": [("trivia", "Viktorina"), ("teams", "Jamoaviy musobaqa"), ("teamscore", "Jamoalar hisobi"), ("challenge", "Topshiriq"), ("winner", "G‘olibni aniqlash"), ("top", "Guruh reytingi")],
    "ru": [("trivia", "Викторина"), ("teams", "Командная игра"), ("teamscore", "Счёт команд"), ("challenge", "Задание"), ("winner", "Розыгрыш"), ("top", "Рейтинг группы")],
    "en": [("trivia", "Trivia"), ("teams", "Team competition"), ("teamscore", "Team score"), ("challenge", "Challenge"), ("winner", "Winner draw"), ("top", "Group top")],
}


def create_bot(token: str | None = None) -> Bot:
    token = token or get_settings().bot_token.get_secret_value()
    if not token:
        raise RuntimeError("BOT_TOKEN is not set (see .env.example)")
    return Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))


def create_storage() -> BaseStorage:
    url = get_settings().redis_url
    if url:
        from aiogram.fsm.storage.redis import RedisStorage  # requires `redis` package

        return RedisStorage.from_url(url)
    return MemoryStorage()


def create_dispatcher(storage: BaseStorage | None = None) -> Dispatcher:
    dp = Dispatcher(storage=storage or MemoryStorage())
    dp.update.outer_middleware(DbSessionMiddleware())
    dp.update.outer_middleware(UserMiddleware())
    throttling = ThrottlingMiddleware(limit=get_settings().bot_rate_limit_per_10s, window_seconds=10)
    dp.message.outer_middleware(throttling)
    dp.callback_query.outer_middleware(throttling)
    dp.include_router(build_root_router())

    @dp.errors()
    async def on_error(event: ErrorEvent) -> bool:
        log.exception("Unhandled error while processing update %s", event.update.update_id, exc_info=event.exception)
        update = event.update
        origin = update.callback_query or update.message
        from_user = getattr(origin, "from_user", None)
        _ = Translator(normalize_language(from_user.language_code if from_user else None))
        try:
            if update.callback_query:
                await update.callback_query.answer(_("common.error"))
            elif update.message and update.message.chat.type == "private":
                await update.message.answer(_("common.error"))
        except Exception:  # noqa: BLE001 - never fail inside the error handler
            pass
        return True

    return dp


async def setup_commands(bot: Bot) -> None:
    for lang in SUPPORTED_LANGUAGES:
        code = None if lang == "uz" else lang
        await bot.set_my_commands(
            [BotCommand(command=c, description=d) for c, d in PRIVATE_COMMANDS[lang]],
            scope=BotCommandScopeAllPrivateChats(),
            language_code=code,
        )
        await bot.set_my_commands(
            [BotCommand(command=c, description=d) for c, d in GROUP_COMMANDS[lang]],
            scope=BotCommandScopeAllGroupChats(),
            language_code=code,
        )


async def on_startup(bot: Bot) -> None:
    async with session_scope() as session:
        added = await seed_predictions(session)
    if added:
        log.info("Seeded %s predictions", added)
    await setup_commands(bot)
    me = await bot.get_me()
    log.info("Bot @%s started", me.username)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    bot = create_bot()
    dp = create_dispatcher(create_storage())
    dp.startup.register(on_startup)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
