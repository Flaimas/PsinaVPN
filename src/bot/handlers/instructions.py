from aiogram import F, Router
from aiogram.types import CallbackQuery

from src.bot.keyboards import InlineKB
from src.bot.keyboards.callbacks import InstuctionPlatform
from src.bot.utils.message import edit_callback_media
from src.common.bot_photos import DEFAULT_PHOTO
from src.common.instructions_text import platform_instructions

router = Router()


@router.callback_query(F.data == "instructions")
async def select_platform(callback: CallbackQuery, kb: InlineKB):
    await callback.answer()
    text = "Выберите вашу платформу:"
    await edit_callback_media(
        callback=callback,
        media=DEFAULT_PHOTO,
        caption=text,
        reply_markup=kb.instructions.select_platform(),
    )


@router.callback_query(InstuctionPlatform.filter())
async def instruction_for_platform(
    callback: CallbackQuery, callback_data: InstuctionPlatform, kb: InlineKB
):
    if callback_data.platform not in type(platform_instructions).model_fields:
        await callback.answer("Инструкция для этой платформы не найдена.", show_alert=True)
        return
    await callback.answer()
    current_platform = getattr(platform_instructions, callback_data.platform)
    await edit_callback_media(
        callback=callback,
        media=DEFAULT_PHOTO,
        caption=current_platform.text,
        reply_markup=kb.instructions.instruction_for_platform(
            current_platform.downloads
        ),
    )
