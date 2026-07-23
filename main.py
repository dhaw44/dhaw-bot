"""
ضوّ (Dhaw) - بوت تليغرام لتتبع انقطاعات الكهرباء بتونس
MVP - Day 1 & 2
"""

import os
import sqlite3
import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# ---------- الإعدادات ----------

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8952717534:AAFQ_goWppU-qrzXBmVktDa_INGHfP3nw2w")

# قائمة المناطق الرئيسية (زيد أو نقص حسب الحاجة)
REGIONS = [
    "تونس العاصمة",
    "أريانة",
    "بن عروس",
    "منوبة",
    "نابل",
    "سوسة",
    "صفاقس",
    "المنستير",
    "القيروان",
    "بنزرت",
    "قابس",
    "قفصة",
]

DB_PATH = "dhaw.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------- قاعدة البيانات ----------

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            region TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            user_id INTEGER NOT NULL,
            region TEXT NOT NULL,
            PRIMARY KEY (user_id, region)
        )
    """)
    conn.commit()
    conn.close()


def add_report(region: str, user_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO reports (region, user_id, timestamp) VALUES (?, ?, ?)",
        (region, user_id, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def get_recent_reports(region: str, minutes: int = 15):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    cutoff = (datetime.now() - timedelta(minutes=minutes)).isoformat()
    c.execute(
        "SELECT user_id, timestamp FROM reports WHERE region=? AND timestamp>=? ORDER BY timestamp DESC",
        (region, cutoff),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_last_reports(region: str, limit: int = 5):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT timestamp FROM reports WHERE region=? ORDER BY timestamp DESC LIMIT ?",
        (region, limit),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def subscribe_user(user_id: int, region: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO subscriptions (user_id, region) VALUES (?, ?)",
        (user_id, region),
    )
    conn.commit()
    conn.close()


def get_subscribers(region: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT user_id FROM subscriptions WHERE region=?", (region,))
    rows = [r[0] for r in c.fetchall()]
    conn.close()
    return rows


# ---------- أدوات مساعدة ----------

def region_keyboard(prefix: str):
    """يبني لوحة أزرار بالمناطق. prefix يحدد الأمر (report/status/sub)"""
    buttons = [
        [InlineKeyboardButton(region, callback_data=f"{prefix}:{region}")]
        for region in REGIONS
    ]
    return InlineKeyboardMarkup(buttons)


# ---------- أوامر البوت ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "أهلاً بيك في بوت ضوّ 💡\n\n"
        "بوت يساعدنا نتابعوا انقطاعات الكهرباء بتونس مع بعضنا.\n\n"
        "الأوامر المتاحة:\n"
        "/report - بلّغ عن انقطاع بمنطقتك\n"
        "/status - شوف آخر التبليغات بمنطقة معينة\n"
        "/subscribe - اشترك بمنطقة عشان توصلك تنبيهات\n"
    )
    await update.message.reply_text(text)


async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار منطقتك:", reply_markup=region_keyboard("report")
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار المنطقة اللي تحب تشوف حالتها:", reply_markup=region_keyboard("status")
    )


async def subscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار المنطقة اللي تحب تشترك فيها للتنبيهات:",
        reply_markup=region_keyboard("sub"),
    )


# ---------- التعامل مع الأزرار ----------

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action, region = query.data.split(":", 1)
    user_id = query.from_user.id

    if action == "report":
        add_report(region, user_id)
        await query.edit_message_text(
            f"تم تسجيل تبليغك: انقطاع بـ {region} ✅\nشكرًا على المساهمة!"
        )

        # تحقق من التبليغات الأخيرة لتفعيل تنبيه جماعي
        recent = get_recent_reports(region, minutes=15)
        unique_users = {r[0] for r in recent}
        if len(unique_users) >= 3:
            subscribers = get_subscribers(region)
            for sub_id in subscribers:
                try:
                    await context.bot.send_message(
                        chat_id=sub_id,
                        text=(
                            f"⚠️ تنبيه: {len(unique_users)} أشخاص بلّغوا عن "
                            f"انقطاع كهرباء بـ {region} خلال آخر 15 دقيقة."
                        ),
                    )
                except Exception as e:
                    logger.warning(f"فشل إرسال تنبيه للمستخدم {sub_id}: {e}")

    elif action == "status":
        reports = get_last_reports(region, limit=5)
        if not reports:
            await query.edit_message_text(f"لا يوجد أي تبليغ بـ {region} حتى الآن.")
        else:
            lines = [f"آخر تبليغات بـ {region}:"]
            for (ts,) in reports:
                dt = datetime.fromisoformat(ts)
                lines.append(f"- {dt.strftime('%Y-%m-%d %H:%M')}")
            await query.edit_message_text("\n".join(lines))

    elif action == "sub":
        subscribe_user(user_id, region)
        await query.edit_message_text(
            f"تم! رح توصلك تنبيهات لما يصير انقطاع مؤكد بـ {region} 🔔"
        )


# ---------- تشغيل البوت ----------

def main():
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("report", report_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("subscribe", subscribe_command))
    app.add_handler(CallbackQueryHandler(button_callback))

    logger.info("البوت اشتغل...")
    app.run_polling()


if __name__ == "__main__":
    main()
