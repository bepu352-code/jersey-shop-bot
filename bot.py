import os
import sqlite3
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, 
    MessageHandler, ConversationHandler, ContextTypes, filters
)

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DB_PATH = "shop.db"

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)

# Категории для проверки
CATEGORIES = {
    "football": "⚽ Футбол",
    "basketball": "🏀 Баскетбол",
    "baseball": "⚾ Бейсбол"
}

# --- СОСТОЯНИЯ ДИАЛОГА ---
ADD_CATEGORY, ADD_NAME, ADD_PRICE, ADD_SIZES, ADD_PHOTO = range(5)

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS products 
                 (id INTEGER PRIMARY KEY, category TEXT, name TEXT, price INTEGER, sizes TEXT, photo_id TEXT)''')
    conn.commit()
    conn.close()

# --- ГЛАВНОЕ МЕНЮ ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("⚽ Футбол", callback_data="cat_football"), InlineKeyboardButton("🏀 Баскетбол", callback_data="cat_basketball")],
        [InlineKeyboardButton("🛒 Корзина", callback_data="cart"), InlineKeyboardButton("📦 Мои заказы", callback_data="orders")]
    ]
    await update.message.reply_text(
        "Добро пожаловать в JERSEY SHOP! 🏀⚽\nВыберите категорию, чтобы посмотреть джерси.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# --- АДМИН-ПАНЕЛЬ ---
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Проверка прав отключена для тестов. Раскомментируйте, когда будете готовы.
    # if update.effective_user.id != ADMIN_ID:
    #     await update.message.reply_text("У вас нет прав.")
    #     return
    
    keyboard = [
        [InlineKeyboardButton("➕ Добавить товар", callback_data="admin_add_product")],
        [InlineKeyboardButton("📦 Список товаров", callback_data="admin_list_products")]
    ]
    await update.message.reply_text("🔐 *Админ-панель*\nВыберите действие:", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# --- ОБРАБОТЧИК КНОПОК АДМИНКИ (КРОМЕ ДОБАВЛЕНИЯ) ---
async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "admin_list_products":
        await query.edit_message_text("Функция просмотра товаров в разработке.")

# --- ТОЧКА ВХОДА В ДИАЛОГ (КНОПКА "ДОБАВИТЬ ТОВАР") ---
async def start_add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    # Очищаем старые данные сессии
    context.user_data.clear()
    context.user_data['new_product'] = {}
    
    await query.edit_message_text(
        "Введите *категорию* товара (football, basketball, baseball):", 
        parse_mode="Markdown"
    )
    return ADD_CATEGORY

# --- ПОШАГОВОЕ ДОБАВЛЕНИЕ ТОВАРА ---
async def add_product_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    category = update.message.text.lower().strip()
    if category not in CATEGORIES:
        await update.message.reply_text("❌ Неверная категория. Введите: football, basketball или baseball.")
        return ADD_CATEGORY
    
    context.user_data['new_product']['category'] = category
    await update.message.reply_text("Введите *название* товара (например: Джерси Реал Мадрид):", parse_mode="Markdown")
    return ADD_NAME

async def add_product_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new_product']['name'] = update.message.text
    await update.message.reply_text("Введите *цену* (только число, например: 3500):", parse_mode="Markdown")
    return ADD_PRICE

async def add_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        price = int(update.message.text)
        context.user_data['new_product']['price'] = price
        await update.message.reply_text("Введите доступные *размеры* через запятую (например: S, M, L, XL):", parse_mode="Markdown")
        return ADD_SIZES
    except ValueError:
        await update.message.reply_text("❌ Ошибка! Введите только число (например: 3500).")
        return ADD_PRICE

async def add_product_sizes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new_product']['sizes'] = update.message.text
    await update.message.reply_text("Отправьте *фото* товара (или напишите 'нет', если фото нет):")
    return ADD_PHOTO

async def add_product_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    photo_id = None
    
    # Проверка: если отправили фото
    if update.message.photo:
        photo_id = update.message.photo[-1].file_id
    # Проверка: если написали "нет"
    elif update.message.text and update.message.text.lower() == 'нет':
        photo_id = None
    else:
        await update.message.reply_text("❌ Пожалуйста, отправьте фото или напишите 'нет'.")
        return ADD_PHOTO

    data = context.user_data.get('new_product', {})
    data['photo_id'] = photo_id
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO products (category, name, price, sizes, photo_id) 
            VALUES (?, ?, ?, ?, ?)
        """, (data.get('category'), data.get('name'), data.get('price'), data.get('sizes'), data.get('photo_id')))
        conn.commit()
        conn.close()
        
        await update.message.reply_text(
            f"✅ Товар успешно добавлен!\n\n"
            f"📦 Категория: {CATEGORIES.get(data.get('category'), 'Неизвестно')}\n"
            f"🏷 Название: {data.get('name')}\n"
            f"💰 Цена: {data.get('price')} ₽\n"
            f"📏 Размеры: {data.get('sizes')}"
        )
    except Exception as e:
        logging.error(f"Ошибка БД: {e}")
        await update.message.reply_text(f"❌ Ошибка сохранения в БД. Попробуйте позже.")
    
    context.user_data.clear()
    return ConversationHandler.END

async def cancel_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Действие отменено.")
    context.user_data.clear()
    return ConversationHandler.END

# --- ЗАПУСК ---
def main():
    if not BOT_TOKEN:
        raise RuntimeError("Установите переменную окружения BOT_TOKEN.")
    
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    # 1. Создаем диалог добавления товара
    conv_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_add_product, pattern="^admin_add_product$")
        ],
        states={
            ADD_CATEGORY: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_category)],
            ADD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_name)],
            ADD_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_price)],
            ADD_SIZES: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_sizes)],
            ADD_PHOTO: [MessageHandler(filters.PHOTO | filters.TEXT, add_product_photo)],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_admin),
            CommandHandler("start", start) # Защита: если нажать /start во время добавления, диалог прервется
        ],
        per_message=False # Убирает предупреждение PTBUserWarning из логов
    )

    # 2. Регистрация обработчиков (ПОРЯДОК ВАЖЕН!)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    
    # Сначала диалог, чтобы он перехватывал кнопку "Добавить товар"
    app.add_handler(conv_handler) 
    
    # Потом общий обработчик для остальных кнопок (Список товаров)
    app.add_handler(CallbackQueryHandler(admin_callback))

    print("Бот запущен...")
    app.run_polling()

if __name__ == "__main__":
    main()
