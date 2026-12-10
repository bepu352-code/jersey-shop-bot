import os
import sqlite3
import logging
from datetime import datetime

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ConversationHandler, ContextTypes, filters
)

BOT_TOKEN = "9220101391:AAFmnkGocm6O4De22f_uw9DUG-MeZ2oZHi8"
ADMIN_ID = int(os.getenv("ADMIN_ID", "8733265921"))
DB_PATH = os.getenv("DB_PATH", "shop.db")

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)

ADD_NAME, ADD_CATEGORY, ADD_PRICE, ADD_SIZES, ADD_PHOTO = range(5)

CATEGORIES = {
    "football": "⚽ Футбол",
    "basketball": "🏀 Баскетбол",
    "baseball": "⚾ Бейсбол",
}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL,
                sizes TEXT NOT NULL,
                photo_id TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                items TEXT NOT NULL,
                total INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Новый'
            )
        """)

def is_admin(user_id):
    return user_id == ADMIN_ID

def main_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["⚽ Футбол", "🏀 Баскетбол"],
            ["⚾ Бейсбол", "🛒 Корзина"],
            ["📦 Мои заказы", "📞 Связаться с продавцом"],
        ],
        resize_keyboard=True
    )

def category_key(text):
    for key, label in CATEGORIES.items():
        if text == label:
            return key
    return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.setdefault("cart", {})
    await update.message.reply_text(
        "Добро пожаловать в JERSEY SHOP! 🏀⚽\n\n"
        "Выберите категорию, чтобы посмотреть джерси.",
        reply_markup=main_keyboard()
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Покупателям: выберите категорию в меню.\n"
    if is_admin(update.effective_user.id):
        msg += (
            "\nКоманды администратора:\n"
            "/add — добавить товар пошагово\n"
            "/products — список товаров\n"
            "/orders — последние заказы\n"
            "/hide ID — скрыть товар\n"
            "/show ID — показать товар"
        )
    await update.message.reply_text(msg)

async def show_category(update, context, category):
    with db() as con:
        rows = con.execute(
            "SELECT * FROM products WHERE active=1 AND category=? ORDER BY id DESC",
            (category,)
        ).fetchall()
    if not rows:
        await update.message.reply_text(
            "В этой категории пока нет товаров. Скоро добавим новинки! 😊"
        )
        return
    for p in rows:
        caption = (
            f"<b>{p['name']}</b>\n"
            f"Цена: <b>{p['price']} ₽</b>\n"
            f"Размеры: {p['sizes']}\n"
            f"Артикул: {p['id']}"
        )
        markup = InlineKeyboardMarkup([[
            InlineKeyboardButton("➕ В корзину", callback_data=f"cartadd:{p['id']}")
        ]])
        await update.message.reply_photo(
            photo=p["photo_id"], caption=caption,
            reply_markup=markup, parse_mode="HTML"
        )

async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    cat = category_key(text)
    if cat:
        await show_category(update, context, cat)
    elif text == "🛒 Корзина":
        await show_cart(update, context)
    elif text == "📦 Мои заказы":
        await update.message.reply_text(
            "Чтобы уточнить статус заказа, напишите продавцу: @Sniker14"
        )
    elif text == "📞 Связаться с продавцом":
        await update.message.reply_text("Продавец: @Sniker14")
    else:
        await update.message.reply_text("Выберите раздел в меню ниже.", reply_markup=main_keyboard())

async def cart_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    action, product_id = q.data.split(":")
    product_id = int(product_id)
    if action == "cartadd":
        with db() as con:
            p = con.execute(
                "SELECT id, name FROM products WHERE id=? AND active=1",
                (product_id,)
            ).fetchone()
        if not p:
            await q.message.reply_text("Этот товар уже недоступен.")
            return
        cart = context.user_data.setdefault("cart", {})
        cart[product_id] = cart.get(product_id, 0) + 1
        await q.message.reply_text(f"Добавлено в корзину: {p['name']} 🛒")
    elif action == "cartremove":
        cart = context.user_data.setdefault("cart", {})
        cart.pop(product_id, None)
        await q.message.reply_text("Товар удалён из корзины.")
        await show_cart_from_callback(q, context)

async def show_cart_from_callback(q, context):
    await render_cart(q.message, context, q.from_user.id)

async def show_cart(update, context):
    await render_cart(update.message, context, update.effective_user.id)

async def render_cart(message, context, user_id):
    cart = context.user_data.setdefault("cart", {})
    if not cart:
        await message.reply_text("Корзина пока пустая.")
        return
    lines, total, buttons = [], 0, []
    with db() as con:
        for pid, qty in list(cart.items()):
            p = con.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
            if not p:
                cart.pop(pid, None)
                continue
            subtotal = p["price"] * qty
            total += subtotal
            lines.append(f"• {p['name']} × {qty} — {subtotal} ₽")
            buttons.append([InlineKeyboardButton(
                f"Убрать: {p['name']}", callback_data=f"cartremove:{pid}"
            )])
    if not lines:
        await message.reply_text("Корзина пока пустая.")
        return
    lines.append(f"\nИтого: {total} ₽")
    buttons.append([InlineKeyboardButton("✅ Оформить заказ", callback_data="checkout")])
    await message.reply_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(buttons))

async def checkout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    await q.message.reply_text(
        "Для оформления заказа отправьте одним сообщением:\n"
        "Имя, номер телефона и удобный способ получения/адрес.\n\n"
        "Например: Андрей, +7..., самовывоз из ПВЗ в центре."
    )
    context.user_data["awaiting_order_details"] = True

async def order_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("awaiting_order_details"):
        return
    cart = context.user_data.setdefault("cart", {})
    if not cart:
        context.user_data["awaiting_order_details"] = False
        await update.message.reply_text("Корзина пуста. Сначала добавьте товары.")
        return
    details = update.message.text.strip()
    lines, total = [], 0
    with db() as con:
        for pid, qty in list(cart.items()):
            p = con.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
            if p:
                subtotal = p["price"] * qty
                total += subtotal
                lines.append(f"{p['name']} × {qty} — {subtotal} ₽")
    if not lines:
        await update.message.reply_text("Товары больше недоступны.")
        return
    items_text = "\n".join(lines)
    with db() as con:
        cur = con.execute(
            "INSERT INTO orders (user_id, customer_name, phone, address, items, total, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (update.effective_user.id, details, "уточнить", "уточнить",
             items_text, total, datetime.now().isoformat(timespec="minutes"))
        )
        order_id = cur.lastrowid
    context.user_data["cart"] = {}
    context.user_data["awaiting_order_details"] = False
    await update.message.reply_text(
        f"Спасибо! Заказ №{order_id} принят. Продавец свяжется с вами для подтверждения. ✅",
        reply_markup=main_keyboard()
    )
    await context.bot.send_message(
        ADMIN_ID,
        f"🛒 НОВЫЙ ЗАКАЗ №{order_id}\n"
        f"Покупатель: {update.effective_user.full_name}\n"
        f"Telegram ID: {update.effective_user.id}\n"
        f"Контакты/получение: {details}\n\n{items_text}\n\nИтого: {total} ₽"
    )

async def add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Нет доступа.")
        return ConversationHandler.END
    await update.message.reply_text("Введите название товара:")
    return ADD_NAME

async def add_name(update, context):
    context.user_data["new_product"] = {"name": update.message.text.strip()}
    keyboard = [[InlineKeyboardButton(label, callback_data=f"newcat:{key}")]
                for key, label in CATEGORIES.items()]
    await update.message.reply_text("Выберите категорию:", reply_markup=InlineKeyboardMarkup(keyboard))
    return ADD_CATEGORY

async def add_category(update, context):
    q = update.callback_query
    await q.answer()
    context.user_data["new_product"]["category"] = q.data.split(":")[1]
    await q.message.reply_text("Введите цену в рублях, только число (например, 2500):")
    return ADD_PRICE

async def add_price(update, context):
    try:
        price = int(update.message.text.strip())
        if price <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("Введите положительное целое число, например 2500.")
        return ADD_PRICE
    context.user_data["new_product"]["price"] = price
    await update.message.reply_text("Введите доступные размеры через запятую (например: S, M, L, XL):")
    return ADD_SIZES

async def add_sizes(update, context):
    context.user_data["new_product"]["sizes"] = update.message.text.strip()
    await update.message.reply_text("Теперь отправьте фотографию товара:")
    return ADD_PHOTO

async def add_photo(update, context):
    if not update.message.photo:
        await update.message.reply_text("Пожалуйста, отправьте именно фотографию.")
        return ADD_PHOTO
    photo_id = update.message.photo[-1].file_id
    p = context.user_data["new_product"]
    with db() as con:
        cur = con.execute(
            "INSERT INTO products (name, category, price, sizes, photo_id) VALUES (?, ?, ?, ?, ?)",
            (p["name"], p["category"], p["price"], p["sizes"], photo_id)
        )
        pid = cur.lastrowid
    await update.message.reply_text(f"Товар добавлен! Артикул: {pid} ✅")
    context.user_data.pop("new_product", None)
    return ConversationHandler.END

async def products_cmd(update, context):
    if not is_admin(update.effective_user.id):
        return
    with db() as con:
        rows = con.execute("SELECT id,name,price,active FROM products ORDER BY id DESC LIMIT 50").fetchall()
    if not rows:
        await update.message.reply_text("Товаров пока нет. Добавить: /add")
        return
    await update.message.reply_text("\n".join(
        f"#{r['id']} — {r['name']} — {r['price']} ₽ — {'активен' if r['active'] else 'скрыт'}"
        for r in rows
    ))

async def orders_cmd(update, context):
    if not is_admin(update.effective_user.id):
        return
    with db() as con:
        rows = con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 20").fetchall()
    if not rows:
        await update.message.reply_text("Заказов пока нет.")
        return
    for r in rows:
        await update.message.reply_text(
            f"Заказ №{r['id']} | {r['created_at']} | {r['total']} ₽\n"
            f"Покупатель ID: {r['user_id']}\n{r['items']}\n"
            f"Данные: {r['customer_name']}\nСтатус: {r['status']}"
        )

async def visibility_cmd(update, context, active):
    if not is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Укажите номер товара, например: /hide 12")
        return
    pid = int(context.args[0])
    with db() as con:
        cur = con.execute("UPDATE products SET active=? WHERE id=?", (active, pid))
    await update.message.reply_text("Готово." if cur.rowcount else "Товар не найден.")

async def hide_cmd(update, context):
    await visibility_cmd(update, context, 0)

async def show_cmd(update, context):
    await visibility_cmd(update, context, 1)

async def error_handler(update, context):
    log.exception("Unhandled error", exc_info=context.error)

def main():
    if not BOT_TOKEN:
        raise RuntimeError("Установите переменную окружения BOT_TOKEN. Не вставляйте токен в публичный код.")
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    add_conv = ConversationHandler(
        entry_points=[CommandHandler("add", add_start)],
        states={
            ADD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_name)],
            ADD_CATEGORY: [CallbackQueryHandler(add_category, pattern=r"^newcat:")],
            ADD_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_price)],
            ADD_SIZES: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_sizes)],
            ADD_PHOTO: [MessageHandler(filters.PHOTO, add_photo)],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(add_conv)
    app.add_handler(CommandHandler("products", products_cmd))
    app.add_handler(CommandHandler("orders", orders_cmd))
    app.add_handler(CommandHandler("hide", hide_cmd))
    app.add_handler(CommandHandler("show", show_cmd))
    app.add_handler(CallbackQueryHandler(cart_callback, pattern=r"^(cartadd|cartremove):"))
    app.add_handler(CallbackQueryHandler(checkout_callback, pattern=r"^checkout$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, order_details), group=0)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router), group=1)
    app.add_error_handler(error_handler)
    # --- Регистрация админ-панели ---
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^admin_"))
    # --- Регистрация админ-панели ---
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^admin_"))
    
    admin_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_callback, pattern="^admin_add_product$")],
        states={
            ADD_CATEGORY: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_category)],
            ADD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_name)],
            ADD_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_price)],
            ADD_SIZES: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_sizes)],
            ADD_PHOTO: [MessageHandler(filters.PHOTO | filters.TEXT, add_product_photo)],
        },
        fallbacks=[CommandHandler("cancel", cancel_admin)]
    )
    app.add_handler(admin_conv)
    
    admin_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_callback, pattern="^admin_add_product$")],
        states={
            ADD_CATEGORY: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_category)],
            ADD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_name)],
            ADD_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_price)],
            ADD_SIZES: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_sizes)],
            ADD_PHOTO: [MessageHandler(filters.PHOTO | filters.TEXT, add_product_photo)],
        },
        fallbacks=[CommandHandler("cancel", cancel_admin)]
    )
    app.add_handler(admin_conv)

    log.info("JERSEY SHOP bot is starting...")
    app.run_polling()
    # ==========================================
# АДМИН-ПАНЕЛЬ (ДОБАВЛЕНИЕ ТОВАРОВ)
# ==========================================

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главное меню админа"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("У вас нет прав для этой команды.")
        return
    
    keyboard = [
        [InlineKeyboardButton("➕ Добавить товар", callback_data="admin_add_product")],
        [InlineKeyboardButton("📦 Список товаров", callback_data="admin_list_products")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("🔐 *Админ-панель*\nВыберите действие:", reply_markup=reply_markup, parse_mode="Markdown")

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопок админки"""
    query = update.callback_query
    await query.answer()
    
    if update.effective_user.id != ADMIN_ID:
        await query.edit_message_text("У вас нет прав.")
        return

    if query.data == "admin_add_product":
        await query.edit_message_text("Введите *категорию* товара (например: football, basketball, baseball):", parse_mode="Markdown")
        return ADD_CATEGORY
    elif query.data == "admin_list_products":
        # Здесь можно добавить вывод списка из БД
        await query.edit_message_text("Функция просмотра товаров в разработке.")


# --- Пошаговое добавление товара ---

async def add_product_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    category = update.message.text.lower().strip()
    if category not in CATEGORIES:
        await update.message.reply_text("❌ Неверная категория. Введите: football, basketball или baseball.")
        return ADD_CATEGORY
    
    context.user_data['new_product'] = {'category': category}
    await update.message.reply_text("Введите *название* товара (например: Джерси Реал Мадрид):", parse_mode="Markdown")
    return ADD_NAME

async def add_product_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    context.user_data['new_product']['name'] = update.message.text
    await update.message.reply_text("Введите *цену* (только число, например: 3500):", parse_mode="Markdown")
    return ADD_PRICE

async def add_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    try:
        price = int(update.message.text)
        context.user_data['new_product']['price'] = price
        await update.message.reply_text("Введите доступные *размеры* через запятую (например: S, M, L, XL):", parse_mode="Markdown")
        return ADD_SIZES
    except ValueError:
        await update.message.reply_text("❌ Ошибка! Введите только число (например: 3500).")
        return ADD_PRICE

async def add_product_sizes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    sizes = update.message.text
    context.user_data['new_product']['sizes'] = sizes
    await update.message.reply_text("Отправьте *фото* товара (или напишите 'нет', если фото нет):")
    return ADD_PHOTO

async def add_product_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    
    photo_id = None
    if update.message.photo:
        photo_id = update.message.photo[-1].file_id
    elif update.message.text.lower() == 'нет':
        photo_id = None
    else:
        await update.message.reply_text("❌ Пожалуйста, отправьте фото или напишите 'нет'.")
        return ADD_PHOTO

    data = context.user_data['new_product']
    data['photo_id'] = photo_id
    
    # --- СОХРАНЕНИЕ В БАЗУ ДАННЫХ ---
    # ВНИМАНИЕ: Здесь вам нужно вставить вашу функцию сохранения в БД.
    # Я написал примерный код, если у вас используется sqlite3 напрямую.
    try:
        import sqlite3
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Пример SQL запроса (проверьте названия колонок в вашей БД!)
        cursor.execute("""
            INSERT INTO products (category, name, price, sizes, photo_id) 
            VALUES (?, ?, ?, ?, ?)
        """, (data['category'], data['name'], data['price'], data['sizes'], data['photo_id']))
        
        conn.commit()
        conn.close()
        
        await update.message.reply_text(
            f"✅ Товар успешно добавлен!\n\n"
            f"📦 Категория: {CATEGORIES[data['category']]}\n"
            f"🏷 Название: {data['name']}\n"
            f"💰 Цена: {data['price']} ₽\n"
            f"📏 Размеры: {data['sizes']}"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка сохранения в БД: {e}")
    
    context.user_data.clear()
    return ConversationHandler.END

async def cancel_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Действие отменено.")
    context.user_data.clear()
    return ConversationHandler.END

# --- РЕГИСТРАЦИЯ ОБРАБОТЧИКОВ ---
# ВАЖНО: Этот блок должен быть добавлен внутрь функции main() перед app.run_polling()
# Если вы не знаете, куда это вставить, напишите мне, я покажу.

if __name__ == "__main__":
    main()
