import os
import sqlite3
import logging
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters
)
# =========================
# НАСТРОЙКИ
# =========================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DB_PATH = "shop.db"
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
CATEGORIES = {
    "football": "⚽ Футбол",
    "basketball": "🏀 Баскетбол",
    "baseball": "⚾ Бейсбол"
}
ADD_CATEGORY, ADD_NAME, ADD_PRICE, ADD_SIZES, ADD_PHOTO = range(5)
# =========================
# БАЗА ДАННЫХ
# =========================
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT,
                name TEXT,
                price INTEGER,
                sizes TEXT,
                photo_id TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                products TEXT,
                total INTEGER,
                status TEXT DEFAULT 'Новый'
            )
        """)
# =========================
# ПРОВЕРКА АДМИНА
# =========================
def is_admin(user_id):
    return ADMIN_ID != 0 and user_id == ADMIN_ID
# =========================
# ГЛАВНОЕ МЕНЮ
# =========================
def main_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚽ Футбол", callback_data="cat_football"),
            InlineKeyboardButton("🏀 Баскетбол", callback_data="cat_basketball")
        ],
        [
            InlineKeyboardButton("⚾ Бейсбол", callback_data="cat_baseball")
        ],
        [
            InlineKeyboardButton("🛒 Корзина", callback_data="cart")
        ],
        [
            InlineKeyboardButton("📦 Мои заказы", callback_data="orders")
        ]
    ])
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🏆 Добро пожаловать в JERSEY SHOP!\n\n"
        "Футбольные, баскетбольные и бейсбольные джерси.\n\n"
        "Выберите категорию:",
        reply_markup=main_keyboard()
    )
# =========================
# АДМИН-ПАНЕЛЬ
# =========================
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Доступ запрещён.")
        return
    keyboard = [
        [InlineKeyboardButton("➕ Добавить товар", callback_data="admin_add_product")],
        [InlineKeyboardButton("📦 Список товаров", callback_data="admin_list_products")],
        [InlineKeyboardButton("🏠 Главное меню", callback_data="home")]
    ]
    await update.message.reply_text(
        "🔐 АДМИН-ПАНЕЛЬ",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
# =========================
# ДОБАВЛЕНИЕ ТОВАРА
# =========================
async def start_add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.edit_message_text("⛔ Доступ запрещён.")
        return ConversationHandler.END
    context.user_data["new_product"] = {}
    await query.edit_message_text(
        "➕ ДОБАВЛЕНИЕ ТОВАРА\n\n"
        "Введите категорию:\n\n"
        "football\n"
        "basketball\n"
        "baseball"
    )
    return ADD_CATEGORY
async def add_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    category = update.message.text.lower().strip()
    if category not in CATEGORIES:
        await update.message.reply_text(
            "❌ Неверная категория. Введите football, basketball или baseball."
        )
        return ADD_CATEGORY
    context.user_data["new_product"]["category"] = category
    await update.message.reply_text("Введите название джерси:")
    return ADD_NAME
async def add_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if not name:
        await update.message.reply_text("Введите название товара.")
        return ADD_NAME
    context.user_data["new_product"]["name"] = name
    await update.message.reply_text("Введите цену в рублях (только число):")
    return ADD_PRICE
async def add_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        price = int(update.message.text.strip())
        if price <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Введите корректную цену, например 3500.")
        return ADD_PRICE
    context.user_data["new_product"]["price"] = price
    await update.message.reply_text(
        "Введите доступные размеры через запятую:\n"
        "Например: S, M, L, XL"
    )
    return ADD_SIZES
async def add_sizes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sizes = update.message.text.strip()
    if not sizes:
        await update.message.reply_text("Введите размеры товара.")
        return ADD_SIZES
    context.user_data["new_product"]["sizes"] = sizes
    await update.message.reply_text(
        "📸 Отправьте фотографию товара.\n"
        "Если фотографии нет, напишите: нет"
    )
    return ADD_PHOTO
async def add_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    photo_id = None
    if update.message.photo:
        photo_id = update.message.photo[-1].file_id
    elif update.message.text and update.message.text.lower().strip() == "нет":
        photo_id = None
    else:
        await update.message.reply_text(
            "❌ Отправьте фотографию или напишите «нет»."
        )
        return ADD_PHOTO
    data = context.user_data["new_product"]
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                INSERT INTO products
                (category, name, price, sizes, photo_id)
                VALUES (?, ?, ?, ?, ?)
            """, (
                data["category"],
                data["name"],
                data["price"],
                data["sizes"],
                photo_id
            ))
        await update.message.reply_text(
            "✅ ТОВАР ДОБАВЛЕН!\n\n"
            f"Категория: {CATEGORIES[data['category']]}\n"
            f"Название: {data['name']}\n"
            f"Цена: {data['price']} ₽\n"
            f"Размеры: {data['sizes']}"
        )
    except Exception:
        logging.exception("Ошибка сохранения товара")
        await update.message.reply_text("❌ Ошибка сохранения товара.")
    context.user_data.pop("new_product", None)
    return ConversationHandler.END
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("new_product", None)
    await update.message.reply_text("❌ Добавление товара отменено.")
    return ConversationHandler.END
# =========================
# КАТАЛОГ
# =========================
async def show_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    category = query.data.replace("cat_", "")
    with sqlite3.connect(DB_PATH) as conn:
        products = conn.execute(
            "SELECT id, name, price, sizes, photo_id FROM products WHERE category=?",
            (category,)
        ).fetchall()
    if not products:
        await query.message.reply_text("Пока товаров в этой категории нет.")
        return
    for product in products:
        product_id, name, price, sizes, photo_id = product
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "🛒 Добавить в корзину",
                callback_data=f"buy_{product_id}"
            )]
        ])
        text = (
            f"🏷 {name}\n"
            f"💰 Цена: {price} ₽\n"
            f"📏 Размеры: {sizes}"
        )
        if photo_id:
            await query.message.reply_photo(
                photo=photo_id,
                caption=text,
                reply_markup=keyboard
            )
        else:
            await query.message.reply_text(
                text,
                reply_markup=keyboard
            )
# =========================
# КОРЗИНА
# =========================
async def buy_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    product_id = int(query.data.replace("buy_", ""))
    with sqlite3.connect(DB_PATH) as conn:
        product = conn.execute(
            "SELECT id, name, price FROM products WHERE id=?",
            (product_id,)
        ).fetchone()
    if not product:
        await query.message.reply_text("Товар не найден.")
        return
    cart = context.user_data.setdefault("cart", [])
    cart.append({
        "id": product[0],
        "name": product[1],
        "price": product[2]
    })
    await query.message.reply_text(
        f"✅ {product[1]} добавлен в корзину!"
    )
async def show_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cart = context.user_data.get("cart", [])
    if not cart:
        await query.message.reply_text("🛒 Ваша корзина пока пуста.")
        return
    total = sum(item["price"] for item in cart)
    text = "🛒 ВАША КОРЗИНА\n\n"
    for item in cart:
        text += f"• {item['name']} — {item['price']} ₽\n"
    text += f"\n💰 ИТОГО: {total} ₽"
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Оформить заказ", callback_data="checkout")],
        [InlineKeyboardButton("🗑 Очистить корзину", callback_data="clear_cart")]
    ])
    await query.message.reply_text(
        text,
        reply_markup=keyboard
    )
async def clear_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["cart"] = []
    await query.message.reply_text("🗑 Корзина очищена.")
# =========================
# ОФОРМЛЕНИЕ ЗАКАЗА
# =========================
async def checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cart = context.user_data.get("cart", [])
    if not cart:
        await query.message.reply_text("Корзина пуста.")
        return
    user = update.effective_user
    total = sum(item["price"] for item in cart)
    products_text = "\n".join(
        f"{item['name']} — {item['price']} ₽"
        for item in cart
    )
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute("""
            INSERT INTO orders (user_id, username, products, total)
            VALUES (?, ?, ?, ?)
        """, (
            user.id,
            user.username or user.full_name,
            products_text,
            total
        ))
        order_id = cursor.lastrowid
    context.user_data["cart"] = []
    await query.message.reply_text(
        f"✅ Заказ №{order_id} оформлен!\n\n"
        f"{products_text}\n\n"
        f"💰 Итого: {total} ₽\n\n"
        "Администратор свяжется с вами для подтверждения заказа."
    )
    if ADMIN_ID:
        try:
            await context.bot.send_message(
                ADMIN_ID,
                f"📦 НОВЫЙ ЗАКАЗ №{order_id}\n\n"
                f"Покупатель: {user.full_name}\n"
                f"Username: @{user.username or 'не указан'}\n"
                f"ID: {user.id}\n\n"
                f"{products_text}\n\n"
                f"💰 Итого: {total} ₽"
            )
        except Exception:
            logging.exception("Не удалось отправить уведомление админу")
# =========================
# МОИ ЗАКАЗЫ
# =========================
async def show_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    with sqlite3.connect(DB_PATH) as conn:
        orders = conn.execute("""
            SELECT id, products, total, status
            FROM orders
            WHERE user_id=?
            ORDER BY id DESC
        """, (update.effective_user.id,)).fetchall()
    if not orders:
        await query.message.reply_text("У вас пока нет заказов.")
        return
    for order in orders:
        await query.message.reply_text(
            f"📦 Заказ №{order[0]}\n\n"
            f"{order[1]}\n\n"
            f"💰 Итого: {order[2]} ₽\n"
            f"Статус: {order[3]}"
        )
# =========================
# СПИСОК ТОВАРОВ АДМИНА
# =========================
async def admin_list_products(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.message.reply_text("⛔ Доступ запрещён.")
        return
    with sqlite3.connect(DB_PATH) as conn:
        products = conn.execute("""
            SELECT id, name, price
            FROM products
            ORDER BY id DESC
        """).fetchall()
    if not products:
        await query.message.reply_text("Товаров пока нет.")
        return
    for product_id, name, price in products:
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "🗑 Удалить",
                callback_data=f"delete_{product_id}"
            )]
        ])
        await query.message.reply_text(
            f"№{product_id} — {name}\n💰 {price} ₽",
            reply_markup=keyboard
        )
async def delete_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.message.reply_text("⛔ Доступ запрещён.")
        return
    product_id = int(query.data.replace("delete_", ""))
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM products WHERE id=?",
            (product_id,)
        )
    await query.edit_message_text("🗑 Товар удалён.")
# =========================
# ОБЩИЙ ОБРАБОТЧИК КНОПОК
# =========================
async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    if data == "home":
        await query.answer()
        await query.message.reply_text(
            "🏠 Главное меню:",
            reply_markup=main_keyboard()
        )
    elif data.startswith("cat_"):
        await show_category(update, context)
    elif data.startswith("buy_"):
        await buy_product(update, context)
    elif data == "cart":
        await show_cart(update, context)
    elif data == "clear_cart":
        await clear_cart(update, context)
    elif data == "checkout":
        await checkout(update, context)
    elif data == "orders":
        await show_orders(update, context)
    elif data == "admin_list_products":
        await admin_list_products(update, context)
    elif data.startswith("delete_"):
        await delete_product(update, context)
# =========================
# ЗАПУСК
# =========================
def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN")
    if not ADMIN_ID:
        raise RuntimeError("Не задан ADMIN_ID")
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    conv_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                start_add_product,
                pattern="^admin_add_product$"
            )
        ],
        states={
            ADD_CATEGORY: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    add_category
                )
            ],
            ADD_NAME: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    add_name
                )
            ],
            ADD_PRICE: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    add_price
                )
            ],
            ADD_SIZES: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    add_sizes
                )
            ],
            ADD_PHOTO: [
                MessageHandler(
                    filters.PHOTO | filters.TEXT,
                    add_photo
                )
            ]
        },
        fallbacks=[
            CommandHandler("cancel", cancel)
        ],
        per_message=False
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    # ВАЖНО: диалог добавления товара регистрируется раньше кнопок
    app.add_handler(conv_handler)
    app.add_handler(CallbackQueryHandler(callbacks))
    print("JERSEY SHOP успешно запущен!")
    app.run_polling()
if __name__ == "__main__":
    main()
