from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


QUICK_REPLIES = [
    "👋 Привет",
    "Как дела?",
    "Что делаешь?",
    "Расскажи о себе",
    "Как прошёл день?",
    "Давай встретимся?",
    "Какие планы на выходные?",
    "Интересный у тебя профиль",
]


def in_chat_keyboard(partner_id: int = 0) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎁 Подарить", callback_data="send_gift"),
                InlineKeyboardButton(text="⚠️ Жалоба", callback_data=f"report_{partner_id}"),
            ],
            [
                InlineKeyboardButton(text="⚡ Быстрые ответы", callback_data="quick_replies"),
                InlineKeyboardButton(text="🚪 Выйти", callback_data="leave_chat"),
            ],
        ]
    )


def partner_message_keyboard(msg_id: int, partner_id: int) -> InlineKeyboardMarkup:
    """Клавиатура под сообщением партнёра: реакции + чат."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="❤️", callback_data=f"rx_love_{msg_id}"),
                InlineKeyboardButton(text="😂", callback_data=f"rx_lol_{msg_id}"),
                InlineKeyboardButton(text="👍", callback_data=f"rx_ok_{msg_id}"),
            ],
            [
                InlineKeyboardButton(text="🎁 Подарить", callback_data="send_gift"),
                InlineKeyboardButton(text="⚠️ Жалоба", callback_data=f"report_{partner_id}"),
            ],
            [
                InlineKeyboardButton(text="⚡ Быстрые ответы", callback_data="quick_replies"),
                InlineKeyboardButton(text="🚪 Выйти", callback_data="leave_chat"),
            ],
        ]
    )


def quick_replies_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    for i in range(0, len(QUICK_REPLIES), 2):
        row = []
        for j, text in enumerate(QUICK_REPLIES[i:i + 2], start=i):
            row.append(InlineKeyboardButton(text=text, callback_data=f"qr_{j}"))
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="🔙 Назад в чат", callback_data="back_to_chat")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def message_actions_keyboard(msg_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ Изменить", callback_data=f"edit_msg_{msg_id}"),
                InlineKeyboardButton(text="🗑 Удалить", callback_data=f"del_msg_{msg_id}"),
            ]
        ]
    )


def edit_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_edit")],
        ]
    )


def reaction_keyboard(message_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="❤️", callback_data=f"rx_love_{message_id}"),
                InlineKeyboardButton(text="😂", callback_data=f"rx_lol_{message_id}"),
                InlineKeyboardButton(text="👍", callback_data=f"rx_ok_{message_id}"),
            ]
        ]
    )