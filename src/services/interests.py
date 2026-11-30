INTERESTS = {
    "cinema": "🎬 Кино",
    "sport": "⚽ Спорт",
    "games": "🎮 Игры",
    "music": "🎵 Музыка",
    "travel": "✈️ Путешествия",
    "reading": "📚 Книги",
    "cooking": "🍳 Кулинария",
    "art": "🎨 Искусство",
    "tech": "💻 Технологии",
    "nature": "🌿 Природа",
}


def get_user_interests(value: str | None) -> list[str]:
    """Преобразует строку 'cinema,sport' в список ['cinema', 'sport']."""
    if not value:
        return []
    return [x.strip() for x in value.split(",") if x.strip()]


def format_interests(value: str | None) -> str:
    """Преобразует 'cinema,sport' в '🎬 Кино, ⚽ Спорт'."""
    keys = get_user_interests(value)
    return ", ".join(INTERESTS.get(k, k) for k in keys) or "—"


def calculate_match(user1_interests: str | None, user2_interests: str | None) -> int:
    """Возвращает процент совпадения (0–100) по интересам."""
    set1 = set(get_user_interests(user1_interests))
    set2 = set(get_user_interests(user2_interests))
    if not set1 or not set2:
        return 0
    common = set1 & set2
    union = set1 | set2
    return int((len(common) / len(union)) * 100)