"""
Maqola Arxivi Telegram Bot
==========================
Admin PDF maqola, uning raqami va sanasini yuklaydi (faqat admin ko'radi).
Foydalanuvchi esa maqola raqamini yozib, kerakli PDF faylni oladi.

Ishga tushirish:
    pip install -r requirements.txt
    python bot.py
"""

import logging
import sqlite3
from datetime import datetime

from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

# ============ SOZLAMALAR ============
BOT_TOKEN = "8821571832:AAHyQsZ81tJNpDvkDybijHpq0XUg6w4r47g"   # @BotFather dan olingan token
ADMIN_IDS = [8463880403]                           # Admin(lar)ning Telegram ID raqami(lari)

DB_NAME = "articles.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ============ DATABASE ============
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_number TEXT UNIQUE NOT NULL,
            article_date TEXT NOT NULL,
            file_id TEXT NOT NULL,
            file_name TEXT,
            added_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def add_article(number, date, file_id, file_name):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO articles (article_number, article_date, file_id, file_name, added_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(article_number) DO UPDATE SET
               article_date=excluded.article_date,
               file_id=excluded.file_id,
               file_name=excluded.file_name,
               added_at=excluded.added_at""",
        (number, date, file_id, file_name, datetime.now().strftime("%Y-%m-%d %H:%M")),
    )
    conn.commit()
    conn.close()


def get_article(number):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute(
        "SELECT article_number, article_date, file_id, file_name FROM articles WHERE article_number = ?",
        (number,),
    )
    row = cur.fetchone()
    conn.close()
    return row


def delete_article(number):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("DELETE FROM articles WHERE article_number = ?", (number,))
    affected = cur.rowcount
    conn.commit()
    conn.close()
    return affected > 0


def count_articles():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM articles")
    n = cur.fetchone()[0]
    conn.close()
    return n


# ============ SUHBAT HOLATLARI ============
ADMIN_WAIT_PDF, ADMIN_WAIT_NUMBER, ADMIN_WAIT_DATE = range(3)
USER_WAIT_NUMBER = 10
DELETE_WAIT_NUMBER = 20


# ============ KLAVIATURALAR ============
def user_menu():
    return ReplyKeyboardMarkup([["🔍 Maqola qidirish"]], resize_keyboard=True)


def admin_menu():
    return ReplyKeyboardMarkup(
        [
            ["📤 Yangi maqola qo'shish"],
            ["🗑 Maqolani o'chirish"],
            ["📊 Statistika"],
            ["⬅️ Chiqish"],
        ],
        resize_keyboard=True,
    )


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


# ============ FOYDALANUVCHI QISMI ============
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Assalomu alaykum! 👋\n\n"
        "Bu bot orqali siz arxivdagi maqolalarni raqami bo'yicha topib, "
        "PDF holida yuklab olishingiz mumkin.\n\n"
        "Qidirish uchun pastdagi tugmani bosing 👇",
        reply_markup=user_menu(),
    )


async def ask_article_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Qidirayotgan maqolangizning raqamini kiriting:",
        reply_markup=ReplyKeyboardRemove(),
    )
    return USER_WAIT_NUMBER


async def search_article(update: Update, context: ContextTypes.DEFAULT_TYPE):
    number = update.message.text.strip()
    row = get_article(number)
    if row:
        _, date, file_id, file_name = row
        await update.message.reply_document(
            document=file_id,
            caption=f"📄 Maqola №{number}\n📅 Sana: {date}",
        )
    else:
        await update.message.reply_text(
            f"❌ {number}-raqamli maqola topilmadi.\nRaqamni tekshirib qaytadan urinib ko'ring."
        )
    await update.message.reply_text("Yana qidirishingiz mumkin 👇", reply_markup=user_menu())
    return ConversationHandler.END


async def cancel_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bekor qilindi.", reply_markup=user_menu())
    return ConversationHandler.END


# ============ ADMIN QISMI ============
async def admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return  # Admin bo'lmaganlarga hech narsa ko'rsatilmaydi
    await update.message.reply_text("Admin panelga xush kelibsiz 👨‍💻", reply_markup=admin_menu())


async def admin_exit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    await update.message.reply_text("Admin paneldan chiqdingiz.", reply_markup=user_menu())


async def admin_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return ConversationHandler.END
    await update.message.reply_text(
        "Yangi maqolaning PDF faylini yuboring 📎",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ADMIN_WAIT_PDF


async def admin_receive_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    if not doc or doc.mime_type != "application/pdf":
        await update.message.reply_text("Iltimos, faqat PDF fayl yuboring.")
        return ADMIN_WAIT_PDF

    context.user_data["pdf_file_id"] = doc.file_id
    context.user_data["pdf_file_name"] = doc.file_name
    await update.message.reply_text("Endi maqola raqamini kiriting (masalan: 145):")
    return ADMIN_WAIT_NUMBER


async def admin_receive_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    number = update.message.text.strip()
    if get_article(number):
        await update.message.reply_text(
            f"⚠️ {number}-raqamli maqola allaqachon mavjud, u yangi fayl bilan almashtiriladi.\n"
            "Endi sanani kiriting (masalan: 23.06.2026):"
        )
    else:
        await update.message.reply_text("Endi sanani kiriting (masalan: 23.06.2026):")
    context.user_data["article_number"] = number
    return ADMIN_WAIT_DATE


async def admin_receive_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    date = update.message.text.strip()
    number = context.user_data["article_number"]
    file_id = context.user_data["pdf_file_id"]
    file_name = context.user_data.get("pdf_file_name", "")

    add_article(number, date, file_id, file_name)

    await update.message.reply_text(
        f"✅ Maqola muvaffaqiyatli saqlandi!\n\n📄 Raqami: {number}\n📅 Sanasi: {date}",
        reply_markup=admin_menu(),
    )
    context.user_data.clear()
    return ConversationHandler.END


async def admin_delete_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return ConversationHandler.END
    await update.message.reply_text(
        "O'chirmoqchi bo'lgan maqolaning raqamini kiriting:",
        reply_markup=ReplyKeyboardRemove(),
    )
    return DELETE_WAIT_NUMBER


async def admin_delete_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    number = update.message.text.strip()
    if delete_article(number):
        await update.message.reply_text(f"🗑 {number}-raqamli maqola o'chirildi.", reply_markup=admin_menu())
    else:
        await update.message.reply_text(f"❌ {number}-raqamli maqola topilmadi.", reply_markup=admin_menu())
    return ConversationHandler.END


async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    n = count_articles()
    await update.message.reply_text(f"📊 Arxivda jami {n} ta maqola mavjud.")


async def admin_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Bekor qilindi.", reply_markup=admin_menu())
    return ConversationHandler.END


# ============ MAIN ============
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    # Foydalanuvchi: maqola qidirish suhbati
    user_search_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^🔍 Maqola qidirish$"), ask_article_number)],
        states={
            USER_WAIT_NUMBER: [MessageHandler(filters.TEXT & ~filters.COMMAND, search_article)],
        },
        fallbacks=[CommandHandler("cancel", cancel_user)],
    )

    # Admin: yangi maqola qo'shish suhbati
    admin_add_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^📤 Yangi maqola qo'shish$"), admin_add_start)],
        states={
            ADMIN_WAIT_PDF: [MessageHandler(filters.Document.PDF, admin_receive_pdf)],
            ADMIN_WAIT_NUMBER: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_receive_number)],
            ADMIN_WAIT_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_receive_date)],
        },
        fallbacks=[CommandHandler("cancel", admin_cancel)],
    )

    # Admin: maqolani o'chirish suhbati
    admin_delete_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^🗑 Maqolani o'chirish$"), admin_delete_start)],
        states={
            DELETE_WAIT_NUMBER: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_delete_number)],
        },
        fallbacks=[CommandHandler("cancel", admin_cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_start))
    app.add_handler(MessageHandler(filters.Regex("^⬅️ Chiqish$"), admin_exit))
    app.add_handler(MessageHandler(filters.Regex("^📊 Statistika$"), admin_stats))

    app.add_handler(user_search_conv)
    app.add_handler(admin_add_conv)
    app.add_handler(admin_delete_conv)

    logger.info("Bot ishga tushdi...")
    app.run_polling()


if __name__ == "__main__":
    main()
