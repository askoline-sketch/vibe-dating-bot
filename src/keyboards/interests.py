from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from src.services.interests import INTERESTS


def interests_keyboard(selected: list[str] | None = None) -> InlineKeyboardMarkup:
    """Клавиатура выбора интересов. Уже выбранные помечаются ✅."""
    selected = selected or []
    buttons = []

    keys = list(INTERESTS.keys())
    for i in range(0, len(keys), 2):
        row = []
        for key in keys[i:i + 2]:
            label = INTERESTS[key]
            mark = "✅ " if key in selected else ""
            row.append(InlineKeyboardButton(
                text=f"{mark}{label}",
                callback_data=f"int_{key}",
            ))
        buttons.append(row)

    buttons.append([InlineKeyboardButton(
        text=f"💾 Сохранить ({len(selected)}/5)",
        callback_data="int_save",
    )])
    return InlineKeyboardMarkup(inline_keyboard=buttons)