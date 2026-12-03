"""✨ 2027 predictions (entertainment only)."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User
from app.handlers.common import PRIVATE, MenuButton, error_text
from app.keyboards.builders import prediction_again_kb, prediction_kb
from app.keyboards.callbacks import PredictionCb
from app.localization import Translator
from app.services import media
from app.services import predictions as prediction_service
from app.services.predictions import CATEGORIES, PredictionError
from app.utils.text import esc

router = Router(name="predictions")


@router.message(PRIVATE, MenuButton("menu.prediction"))
async def prediction_menu(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.clear()
    await message.answer(_("prediction.menu"), reply_markup=prediction_kb(user.language))


@router.callback_query(PredictionCb.filter(F.category.in_({*CATEGORIES, "random"})))
async def cb_prediction(
    callback: CallbackQuery, callback_data: PredictionCb, session: AsyncSession, user: User, _: Translator
) -> None:
    category = None if callback_data.category == "random" else callback_data.category
    try:
        prediction = await prediction_service.random_prediction(session, user, category)
    except PredictionError as exc:
        await callback.answer(error_text(_, exc.code), show_alert=True)
        return
    await callback.answer("🔮")
    if not isinstance(callback.message, Message):
        return
    png = await media.prediction_png(prediction)
    await callback.message.answer_photo(
        BufferedInputFile(png, filename="qorbobo_prediction.png"),
        caption=_(
            "prediction.result",
            category=_(f"prediction.categories.{prediction.category}"),
            text=esc(prediction.text),
            disclaimer=_("prediction.disclaimer"),
        ),
        reply_markup=prediction_again_kb(user.language, callback_data.category),
    )
