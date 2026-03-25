import asyncio
import logging
import sys
import traceback
from datetime import datetime
from typing import Optional
from aiogram import Bot, Dispatcher, types, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BufferedInputFile
from aiogram.exceptions import (
    TelegramNetworkError, 
    TelegramRetryAfter,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound
)

from config import BOT_TOKEN, ADMIN_IDS, LOG_CHANNEL_ID, COLORS
from database import Database
from keyboards import *
from utils import venice_api

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ================== ИНИЦИАЛИЗАЦИЯ ==================
# СНАЧАЛА создаем все объекты
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())
db = Database()

logger.info("✅ Компоненты инициализированы")

# ================== FSM СОСТОЯНИЯ ==================
class ChatStates(StatesGroup):
    waiting_for_prompt = State()
    waiting_for_image_prompt = State()

class AdminStates(StatesGroup):
    waiting_for_price = State()

# ================== УТИЛИТЫ С ЗАЩИТОЙ ==================
async def safe_send(chat_id: int, text: str, keyboard=None, retry=3) -> Optional[types.Message]:
    if not text:
        text = "⚠️ Пустой ответ"
    
    for attempt in range(retry):
        try:
            if len(text) > 4000:
                parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
                last_msg = None
                for part in parts:
                    last_msg = await bot.send_message(chat_id, part, reply_markup=keyboard if part == parts[-1] else None)
                    await asyncio.sleep(0.5)
                return last_msg
            else:
                return await bot.send_message(chat_id, text, reply_markup=keyboard)
        except TelegramRetryAfter as e:
            wait = e.retry_after
            logger.warning(f"Rate limited. Waiting {wait} seconds...")
            await asyncio.sleep(wait)
        except TelegramForbiddenError:
            logger.error(f"User {chat_id} blocked the bot")
            return None
        except TelegramNotFound:
            logger.error(f"Chat {chat_id} not found")
            return None
        except TelegramNetworkError as e:
            logger.error(f"Network error: {e}")
            if attempt < retry - 1:
                await asyncio.sleep(2 ** attempt)
            else:
                return None
        except Exception as e:
            logger.error(f"Unexpected error in safe_send: {e}")
            if attempt < retry - 1:
                await asyncio.sleep(1)
            else:
                return None
    return None

async def safe_delete(chat_id: int, message_id: int) -> bool:
    try:
        await bot.delete_message(chat_id, message_id)
        return True
    except (TelegramNotFound, TelegramBadRequest):
        return False
    except Exception as e:
        logger.error(f"Error deleting message: {e}")
        return False

def format_profile(user_id: int, user_data: dict) -> str:
    mode_ru = "Нормальный" if user_data.get("mode") == "normal" else "🔞 Без цензуры"
    
    has_sub = db.check_subscription(user_id) if db else False
    sub_text = "✅ Активна" if has_sub else "❌ Нет"
    
    try:
        can_gen, gen_today = db.check_daily_limit(user_id) if db else (True, 0)
    except:
        can_gen, gen_today = True, 0
    limit_text = f"{gen_today}/1 (бесплатно)" if not has_sub else "∞ (подписка)"
    
    return f"""
{COLORS['separator']}
👤 <b>ПРОФИЛЬ</b>
{COLORS['separator']}

🆔 ID: <code>{user_id}</code>
🎭 Режим: {mode_ru}
💎 Подписка: {sub_text}
🎨 Генераций сегодня: {limit_text}
{COLORS['separator']}
"""

# ================== ГЛОБАЛЬНЫЙ ОБРАБОТЧИК ОШИБОК ==================
@dp.errors()
async def errors_handler(update: types.Update, exception: Exception) -> bool:
    try:
        error_text = f"❌ Ошибка: {type(exception).__name__}: {exception}"
        logger.error(error_text)
        logger.error(traceback.format_exc())
        
        if update and update.message:
            await safe_send(update.message.chat.id, "⚠️ Произошла ошибка. Попробуй позже.")
        elif update and update.callback_query:
            try:
                await update.callback_query.answer("⚠️ Ошибка", show_alert=False)
            except:
                pass
        
        if LOG_CHANNEL_ID and LOG_CHANNEL_ID != 0:
            try:
                await bot.send_message(
                    LOG_CHANNEL_ID,
                    f"⚠️ <b>Ошибка в боте</b>\n{error_text}"
                )
            except:
                pass
    except:
        pass
    return True

# ================== КОМАНДЫ ==================
@dp.message(Command("start"))
async def cmd_start(msg: types.Message):
    try:
        user_id = msg.from_user.id
        username = msg.from_user.username
        
        if db:
            db.create_user(user_id, username)
        
        welcome = f"""
{COLORS['separator']}
🤖 <b>VENICE AI БОТ</b>
{COLORS['separator']}

Привет, {msg.from_user.first_name}!

Я бот с двумя режимами:
⚪️ Нормальный - вежливый ассистент
⚫️ Без цензуры - полная свобода

Также умею генерировать изображения:
• 1 генерация в день бесплатно
• Безлимит с подпиской

Выбери действие в меню ниже 👇
{COLORS['separator']}
"""
        await safe_send(user_id, welcome, get_main_keyboard())
    except Exception as e:
        logger.error(f"Error in cmd_start: {e}")

@dp.message(F.text == "💬 Чат")
async def chat_mode(msg: types.Message, state: FSMContext):
    try:
        await state.set_state(ChatStates.waiting_for_prompt)
        await safe_send(
            msg.chat.id,
            "💭 Отправь мне сообщение, и я отвечу...",
            get_back_keyboard("main")
        )
    except Exception as e:
        logger.error(f"Error in chat_mode: {e}")

@dp.message(ChatStates.waiting_for_prompt)
async def handle_chat(msg: types.Message, state: FSMContext):
    user_id = msg.from_user.id
    
    try:
        mode = db.get_mode(user_id) if db else "normal"
        
        wait_msg = await safe_send(user_id, "⏳ Думаю...")
        
        try:
            response = await asyncio.wait_for(
                venice_api.chat_completion(
                    messages=[{"role": "user", "content": msg.text}],
                    mode=mode
                ),
                timeout=45
            )
        except asyncio.TimeoutError:
            response = None
            await safe_send(user_id, "⏰ Превышено время ожидания ответа от API")
        
        if wait_msg and wait_msg.message_id:
            await safe_delete(user_id, wait_msg.message_id)
        
        if response:
            await safe_send(user_id, response, get_main_keyboard())
        else:
            await safe_send(user_id, "❌ Не удалось получить ответ от API", get_main_keyboard())
    except Exception as e:
        logger.error(f"Error in handle_chat: {e}")
        await safe_send(user_id, "⚠️ Произошла внутренняя ошибка", get_main_keyboard())
    finally:
        await state.clear()

@dp.message(F.text == "🎨 Генерация")
async def image_mode(msg: types.Message, state: FSMContext):
    user_id = msg.from_user.id
    
    try:
        if not db:
            await safe_send(user_id, "❌ База данных недоступна")
            return
        
        can_gen, gen_today = db.check_daily_limit(user_id)
        
        if not can_gen:
            prices = db.get_subscription_prices()
            await safe_send(
                user_id,
                f"❌ Лимит на сегодня исчерпан (1/1)\n\nКупи подписку для безлимитной генерации:",
                get_subscription_keyboard(prices)
            )
            return
        
        await state.set_state(ChatStates.waiting_for_image_prompt)
        await safe_send(
            user_id,
            "🖼️ Отправь описание того, что хочешь сгенерировать...",
            get_back_keyboard("main")
        )
    except Exception as e:
        logger.error(f"Error in image_mode: {e}")
        await safe_send(user_id, "⚠️ Ошибка при проверке лимитов")

@dp.message(ChatStates.waiting_for_image_prompt)
async def handle_image(msg: types.Message, state: FSMContext):
    user_id = msg.from_user.id
    
    try:
        wait_msg = await safe_send(user_id, "🎨 Генерирую изображение... (до 60 сек)")
        
        try:
            image_bytes = await asyncio.wait_for(
                venice_api.generate_image(msg.text),
                timeout=65
            )
        except asyncio.TimeoutError:
            image_bytes = None
            await safe_send(user_id, "⏰ Превышено время ожидания генерации")
        
        if wait_msg and wait_msg.message_id:
            await safe_delete(user_id, wait_msg.message_id)
        
        if image_bytes:
            if db:
                db.increment_image_count(user_id)
            
            try:
                await bot.send_photo(
                    user_id,
                    photo=BufferedInputFile(image_bytes, filename="generated.png"),
                    caption=f"✅ По запросу: {msg.text[:100]}..."
                )
                await safe_send(user_id, "Что дальше?", get_main_keyboard())
            except Exception as e:
                logger.error(f"Error sending photo: {e}")
                await safe_send(user_id, "❌ Ошибка при отправке изображения", get_main_keyboard())
        else:
            await safe_send(user_id, "❌ Ошибка генерации изображения", get_main_keyboard())
    except Exception as e:
        logger.error(f"Error in handle_image: {e}")
        await safe_send(user_id, "⚠️ Произошла ошибка при генерации")
    finally:
        await state.clear()

@dp.message(F.text == "⚙️ Режим")
async def show_mode(msg: types.Message):
    try:
        user_id = msg.from_user.id
        current_mode = db.get_mode(user_id) if db else "normal"
        
        await safe_send(
            user_id,
            f"{COLORS['separator']}\n⚙️ <b>ВЫБОР РЕЖИМА</b>\n{COLORS['separator']}",
            get_mode_keyboard(current_mode)
        )
    except Exception as e:
        logger.error(f"Error in show_mode: {e}")

@dp.callback_query(F.data.startswith("mode_"))
async def set_mode(cb: types.CallbackQuery):
    try:
        mode = cb.data.replace("mode_", "")
        user_id = cb.from_user.id
        
        if db:
            db.set_mode(user_id, mode)
        
        mode_names = {"normal": "⚪️ Нормальный", "uncensored": "⚫️ Без цензуры"}
        try:
            await cb.answer(f"Режим изменен на {mode_names[mode]}")
        except:
            pass
        
        await safe_send(
            user_id,
            f"✅ Режим изменен на {mode_names[mode]}",
            get_main_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in set_mode: {e}")

@dp.message(F.text == "👤 Профиль")
async def show_profile(msg: types.Message):
    try:
        user_id = msg.from_user.id
        
        if not db:
            await safe_send(user_id, "❌ База данных недоступна")
            return
        
        user_data = db.get_user(user_id)
        
        if user_data:
            prices = db.get_subscription_prices()
            await safe_send(
                user_id,
                format_profile(user_id, user_data),
                get_subscription_keyboard(prices) if not db.check_subscription(user_id) else get_back_keyboard("main")
            )
    except Exception as e:
        logger.error(f"Error in show_profile: {e}")

@dp.callback_query(F.data.startswith("sub_"))
async def buy_subscription(cb: types.CallbackQuery):
    try:
        sub_type = cb.data.replace("sub_", "")
        user_id = cb.from_user.id
        
        if not db:
            await cb.answer("❌ База данных недоступна")
            return
        
        prices = db.get_subscription_prices()
        price = prices.get(sub_type, 50)
        
        sub_names = {
            "3days": "3 дня",
            "week": "Неделя",
            "month": "Месяц"
        }
        
        await bot.send_invoice(
            chat_id=user_id,
            title=f"Подписка {sub_names[sub_type]}",
            description=f"Безлимитная генерация изображений на {sub_names[sub_type].lower()}",
            payload=f"sub_{sub_type}_{user_id}",
            provider_token="",
            currency="XTR",
            prices=[types.LabeledPrice(label=sub_names[sub_type], amount=price)],
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(text=f"💫 Оплатить {price} ⭐", pay=True)],
                [types.InlineKeyboardButton(text="◀️ Отмена", callback_data="back_to_profile")]
            ])
        )
        
        try:
            await cb.answer()
        except:
            pass
    except Exception as e:
        logger.error(f"Error in buy_subscription: {e}")

@dp.pre_checkout_query()
async def pre_checkout(q: types.PreCheckoutQuery):
    try:
        await bot.answer_pre_checkout_query(q.id, ok=True)
    except Exception as e:
        logger.error(f"Error in pre_checkout: {e}")

@dp.message(F.successful_payment)
async def payment_success(msg: types.Message):
    try:
        user_id = msg.from_user.id
        payload = msg.successful_payment.invoice_payload
        
        if payload.startswith("sub_") and db:
            parts = payload.split("_")
            sub_type = parts[1]
            amount = msg.successful_payment.total_amount
            
            db.add_subscription(user_id, sub_type, amount)
            
            await safe_send(
                user_id,
                f"✅ Подписка оформлена!\n\nТы можешь генерировать изображения без лимитов.",
                get_main_keyboard()
            )
            
            if LOG_CHANNEL_ID and LOG_CHANNEL_ID != 0:
                try:
                    await bot.send_message(
                        LOG_CHANNEL_ID,
                        f"💰 Новая подписка!\nПользователь: {user_id}\nТип: {sub_type}\nСумма: {amount} ⭐"
                    )
                except:
                    pass
    except Exception as e:
        logger.error(f"Error in payment_success: {e}")

# ================== АДМИН-КОМАНДЫ ==================
@dp.message(Command("admin"))
async def cmd_admin(msg: types.Message):
    try:
        if msg.from_user.id not in ADMIN_IDS:
            await safe_send(msg.chat.id, "❌ У вас нет прав администратора")
            return
        
        await safe_send(msg.chat.id, "🛠 Админ-панель", get_admin_keyboard())
    except Exception as e:
        logger.error(f"Error in cmd_admin: {e}")

@dp.callback_query(F.data == "admin_prices")
async def admin_prices(cb: types.CallbackQuery):
    try:
        if cb.from_user.id not in ADMIN_IDS:
            try:
                await cb.answer("❌ Нет прав")
            except:
                pass
            return
        
        if not db:
            await cb.answer("❌ База данных недоступна")
            return
        
        prices = db.get_subscription_prices()
        
        try:
            await cb.answer()
        except:
            pass
        
        await safe_send(
            cb.message.chat.id,
            f"💰 Текущие цены:\n\n3 дня: {prices['3days']} ⭐\nНеделя: {prices['week']} ⭐\nМесяц: {prices['month']} ⭐\n\nВыбери, что хочешь изменить:",
            get_prices_edit_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in admin_prices: {e}")

@dp.callback_query(F.data.startswith("edit_price_"))
async def edit_price_start(cb: types.CallbackQuery, state: FSMContext):
    try:
        if cb.from_user.id not in ADMIN_IDS:
            try:
                await cb.answer("❌ Нет прав")
            except:
                pass
            return
        
        sub_type = cb.data.replace("edit_price_", "")
        await state.update_data(sub_type=sub_type)
        
        type_names = {"3days": "3 дня", "week": "неделю", "month": "месяц"}
        
        try:
            await cb.answer()
        except:
            pass
        
        await safe_send(
            cb.message.chat.id,
            f"💰 Введи новую цену для подписки на {type_names[sub_type]} (в Stars):",
            get_cancel_keyboard()
        )
        
        await state.set_state(AdminStates.waiting_for_price)
    except Exception as e:
        logger.error(f"Error in edit_price_start: {e}")

@dp.message(AdminStates.waiting_for_price)
async def edit_price_final(msg: types.Message, state: FSMContext):
    try:
        if msg.from_user.id not in ADMIN_IDS:
            await safe_send(msg.chat.id, "❌ Нет прав")
            await state.clear()
            return
        
        try:
            price = int(msg.text.strip())
            if price <= 0:
                raise ValueError
        except:
            await safe_send(msg.chat.id, "❌ Введи положительное число")
            return
        
        data = await state.get_data()
        sub_type = data.get("sub_type")
        
        if db:
            db.update_subscription_price(sub_type, price)
        
        await safe_send(
            msg.chat.id,
            f"✅ Цена обновлена!",
            get_admin_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in edit_price_final: {e}")
    finally:
        await state.clear()

@dp.callback_query(F.data == "admin_stats")
async def admin_stats(cb: types.CallbackQuery):
    try:
        if cb.from_user.id not in ADMIN_IDS:
            try:
                await cb.answer("❌ Нет прав")
            except:
                pass
            return
        
        try:
            await cb.answer()
        except:
            pass
        
        if not db:
            await safe_send(cb.message.chat.id, "❌ База данных недоступна")
            return
        
        try:
            with db.get_conn() as conn:
                total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                total_subs = conn.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0]
        except:
            total_users = "?"
            total_subs = "?"
        
        await safe_send(
            cb.message.chat.id,
            f"📊 Статистика:\n\n👥 Всего пользователей: {total_users}\n💰 Всего покупок: {total_subs}",
            get_admin_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in admin_stats: {e}")

# ================== НАВИГАЦИЯ ==================
@dp.callback_query(F.data.startswith("back_"))
async def back_navigation(cb: types.CallbackQuery, state: FSMContext):
    try:
        dest = cb.data.replace("back_", "")
        
        await state.clear()
        try:
            await cb.answer()
        except:
            pass
        
        if dest == "main":
            await safe_send(cb.message.chat.id, "Главное меню:", get_main_keyboard())
        elif dest == "profile":
            if db:
                user_data = db.get_user(cb.from_user.id)
                prices = db.get_subscription_prices()
                await safe_send(
                    cb.message.chat.id,
                    format_profile(cb.from_user.id, user_data),
                    get_subscription_keyboard(prices) if not db.check_subscription(cb.from_user.id) else get_back_keyboard("main")
                )
        elif dest == "to_profile":
            if db:
                user_data = db.get_user(cb.from_user.id)
                prices = db.get_subscription_prices()
                await safe_send(
                    cb.message.chat.id,
                    format_profile(cb.from_user.id, user_data),
                    get_back_keyboard("profile")
                )
        elif dest == "admin":
            await safe_send(cb.message.chat.id, "🛠 Админ-панель", get_admin_keyboard())
    except Exception as e:
        logger.error(f"Error in back_navigation: {e}")

@dp.callback_query(F.data == "cancel")
async def cancel_action(cb: types.CallbackQuery, state: FSMContext):
    try:
        await state.clear()
        try:
            await cb.answer("❌ Отменено")
        except:
            pass
        await safe_send(cb.message.chat.id, "Главное меню:", get_main_keyboard())
    except Exception as e:
        logger.error(f"Error in cancel_action: {e}")

@dp.callback_query(F.data == "admin_back")
async def admin_back(cb: types.CallbackQuery):
    try:
        try:
            await cb.answer()
        except:
            pass
        await safe_send(cb.message.chat.id, "🛠 Админ-панель", get_admin_keyboard())
    except Exception as e:
        logger.error(f"Error in admin_back: {e}")

@dp.callback_query(F.data == "back_to_main")
async def back_to_main(cb: types.CallbackQuery):
    try:
        try:
            await cb.answer()
        except:
            pass
        await safe_send(cb.message.chat.id, "Главное меню:", get_main_keyboard())
    except Exception as e:
        logger.error(f"Error in back_to_main: {e}")

@dp.callback_query(F.data == "back_to_profile")
async def back_to_profile(cb: types.CallbackQuery):
    try:
        try:
            await cb.answer()
        except:
            pass
        
        if db:
            user_data = db.get_user(cb.from_user.id)
            prices = db.get_subscription_prices()
            await safe_send(
                cb.message.chat.id,
                format_profile(cb.from_user.id, user_data),
                get_subscription_keyboard(prices) if not db.check_subscription(cb.from_user.id) else get_back_keyboard("main")
            )
    except Exception as e:
        logger.error(f"Error in back_to_profile: {e}")

# ================== ФУНКЦИИ ЗАПУСКА ==================
async def on_startup():
    logger.info("🔄 Бот запускается...")
    
    for attempt in range(5):
        try:
            me = await bot.get_me()
            logger.info(f"✅ Бот @{me.username} успешно подключен")
            
            # Уведомляем админа о запуске
            for admin_id in ADMIN_IDS:
                try:
                    await safe_send(admin_id, "✅ Бот запущен и готов к работе")
                except:
                    pass
            break
        except TelegramNetworkError as e:
            logger.warning(f"⚠️ Ошибка сети при запуске (попытка {attempt + 1}/5): {e}")
            if attempt < 4:
                await asyncio.sleep(5 * (attempt + 1))
            else:
                logger.error("❌ Не удалось подключиться к Telegram API после 5 попыток")
        except Exception as e:
            logger.error(f"❌ Неожиданная ошибка при запуске: {e}")
            if attempt < 4:
                await asyncio.sleep(5)
            else:
                raise

async def on_shutdown():
    logger.info("🔄 Бот останавливается...")
    
    for admin_id in ADMIN_IDS:
        try:
            await safe_send(admin_id, "⚠️ Бот остановлен")
        except:
            pass
    
    if venice_api:
        try:
            await venice_api.close()
        except:
            pass
    
    await asyncio.sleep(1)
    logger.info("✅ Бот остановлен")

# Регистрируем обработчики запуска/остановки
dp.startup.register(on_startup)
dp.shutdown.register(on_shutdown)

# ================== ЗАПУСК ==================
async def main():
    while True:
        try:
            logger.info("🚀 Запуск polling...")
            await dp.start_polling(bot)
            break
        except TelegramNetworkError as e:
            logger.error(f"❌ Ошибка сети: {e}")
            logger.info("🔄 Перезапуск через 10 секунд...")
            await asyncio.sleep(10)
        except Exception as e:
            logger.critical(f"❌ Критическая ошибка: {e}")
            logger.critical(traceback.format_exc())
            logger.info("🔄 Перезапуск через 30 секунд...")
            await asyncio.sleep(30)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("👋 Бот остановлен пользователем")
    except Exception as e:
        logger.critical(f"💥 Фатальная ошибка: {e}")
        logger.critical(traceback.format_exc())