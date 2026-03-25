from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

def get_main_keyboard():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💬 Чат"), KeyboardButton(text="🎨 Генерация")],
            [KeyboardButton(text="⚙️ Режим"), KeyboardButton(text="👤 Профиль")]
        ],
        resize_keyboard=True,
        input_field_placeholder="Выбери действие..."
    )
    return keyboard

def get_mode_keyboard(current_mode: str):
    builder = InlineKeyboardBuilder()
    
    normal_btn = f"{'✅ ' if current_mode == 'normal' else '⚪️ '}Нормальный"
    uncensored_btn = f"{'✅ ' if current_mode == 'uncensored' else '⚪️ '}Без цензуры"
    
    builder.row(
        InlineKeyboardButton(text=normal_btn, callback_data="mode_normal"),
        InlineKeyboardButton(text=uncensored_btn, callback_data="mode_uncensored")
    )
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main"))
    
    return builder.as_markup()

def get_subscription_keyboard(prices: dict):
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=f"3 дня - {prices['3days']} ⭐", callback_data="sub_3days"),
        InlineKeyboardButton(text=f"Неделя - {prices['week']} ⭐", callback_data="sub_week")
    )
    builder.row(
        InlineKeyboardButton(text=f"Месяц - {prices['month']} ⭐", callback_data="sub_month")
    )
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_profile"))
    
    return builder.as_markup()

def get_admin_keyboard():
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="💰 Изменить цены", callback_data="admin_prices"),
        InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")
    )
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main"))
    
    return builder.as_markup()

def get_prices_edit_keyboard():
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="3 дня", callback_data="edit_price_3days"),
        InlineKeyboardButton(text="Неделя", callback_data="edit_price_week")
    )
    builder.row(
        InlineKeyboardButton(text="Месяц", callback_data="edit_price_month")
    )
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="admin_back"))
    
    return builder.as_markup()

def get_back_keyboard(action: str):
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Назад", callback_data=f"back_{action}")
    return builder.as_markup()

def get_cancel_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="cancel")
    return builder.as_markup()