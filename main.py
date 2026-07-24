"""
ضوّ (Dhaw) - بوت تليغرام لتتبع انقطاعات الكهرباء بتونس
MVP - نسخة محدثة بالولايات والمعتمديات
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

BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise SystemExit(
        "خطأ: لازم تحط توكن البوت في متغير بيئة اسمه BOT_TOKEN.\n"
        "محليًا: set BOT_TOKEN=توكنك (Windows) أو export BOT_TOKEN=توكنك (Mac/Linux)\n"
        "على Railway: تبويب Variables → أضف BOT_TOKEN"
    )

ADMIN_ID = 7775375745  # صاحب البوت - المخول باستخدام /reset
REPORT_COOLDOWN_MINUTES = 10  # أقل مدة بين تبليغين لنفس المستخدم بنفس المنطقة

# الولايات ومعتمدياتها (24 ولاية). القائمة قابلة للتعديل والإكمال يدويًا هنا.
GOVERNORATES = {
    "تونس": ["قرطاج", "باب البحر", "باب سويقة", "الكرم", "المنزه", "المرسى",
              "حلق الوادي", "العمران", "العمران الأعلى", "الزهور", "السيجومي",
              "الوردية", "جبل الجلود", "سيدي حسين", "سيدي البشير", "حي الخضراء",
              "باردو", "المدينة", "الكبارية"],
    "أريانة": ["أريانة المدينة", "رواد", "سكرة", "سيدي ثابت", "قلعة الأندلس",
               "المنيهلة", "التضامن", "الغزالة"],
    "بن عروس": ["بن عروس", "رادس", "حمام الأنف", "حمام الشط", "مقرين", "المروج",
                "فوشانة", "بومهل البساتين", "مرناق", "الزهراء"],
    "منوبة": ["منوبة", "دوار هيشر", "التضامن", "وادي الليل", "طبربة",
              "برج العامري", "الجديدة", "البطان"],
    "نابل": ["نابل", "قربة", "منزل تميم", "دار شعبان الفهري", "بني خيار",
             "الحمامات", "بوعرقوب", "سليمان", "منزل بوزلفة", "قليبية",
             "الميدة", "هوارية", "تاكلسة", "بني خلاد", "زاوية جديدي"],
    "زغوان": ["زغوان", "الفحص", "بئر مشارقة", "الزريبة", "صواف"],
    "بنزرت": ["بنزرت الشمالية", "بنزرت الجنوبية", "جرزونة", "ماطر", "سجنان",
              "جومين", "غار الملح", "رأس الجبل", "العالية", "منزل جميل",
              "عين قرمة", "تينجة", "منزل بورقيبة"],
    "باجة": ["باجة الشمالية", "باجة الجنوبية", "نفزة", "تبرسق", "مجاز الباب",
             "تيبار", "عمدون", "قوسة", "تستور"],
    "جندوبة": ["جندوبة", "جندوبة الشمالية", "بوسالم", "طبرقة", "عين دراهم",
               "فرنانة", "وادي مليز", "غار الدماء", "بلطة بوعوان"],
    "الكاف": ["الكاف الغربية", "الكاف الشرقية", "الدهماني", "نبر", "الطويرف",
              "الساقية", "جريصة", "سرس", "القلعة الخصبة", "القلعة الكبرى",
              "تاجروين", "كسور"],
    "سليانة": ["سليانة الشمالية", "سليانة الجنوبية", "بوعرادة", "الروحية",
               "كسرى", "برقو", "مكثر", "الكريب", "قعفور", "سيدي بورويس"],
    "القيروان": ["القيروان الشمالية", "القيروان الجنوبية", "الشبيكة", "حفوز",
                 "نصر الله", "الوسلاتية", "الشراردة", "السبيخة",
                 "بوحجلة", "حاجب العيون"],
    "القصرين": ["القصرين الشمالية", "القصرين الجنوبية", "سبيطلة", "فوسانة",
                "فريانة", "تالة", "حيدرة", "جدليان", "ماجل بلعباس", "سبيبة", "الشعاب"],
    "سيدي بوزيد": ["سيدي بوزيد الشرقية", "سيدي بوزيد الغربية", "جلمة",
                   "منزل بوزيان", "المزونة", "بئر الحفي", "سبالة أولاد عسكر",
                   "سيدي علي بن عون", "أولاد حفوز", "المكناسي", "الرقاب", "السعدة"],
    "قابس": ["قابس المدينة", "قابس الغربية", "قابس الجنوبية", "المطوية",
             "غنوش", "منزل الحبيب", "الحامة", "متوة", "شنني"],
    "مدنين": ["مدنين الشمالية", "مدنين الجنوبية", "بني خداش", "حومة السوق",
              "ميدون", "أجيم", "جرجيس"],
    "تطاوين": ["تطاوين الشمالية", "تطاوين الجنوبية", "غمراسن", "ذهيبة",
               "بئر الأحمر", "الصمار"],
    "قبلي": ["قبلي الشمالية", "قبلي الجنوبية", "دوز الشمالية", "دوز الجنوبية", "سوق الأحد"],
    "توزر": ["توزر", "دقاش", "نفطة", "حزوة"],
    "قفصة": ["قفصة الشمالية", "قفصة الجنوبية", "أم العرائس", "المتلوي",
             "الرديف", "المظيلة", "السند", "القصر", "بلخير"],
    "صفاقس": ["صفاقس المدينة", "صفاقس الغربية", "صفاقس الجنوبية", "ساقية الزيت",
              "ساقية الدائر", "عقارب", "جبنيانة", "الحنشة", "بئر علي بن خليفة",
              "منزل شاكر", "طينة"],
    "المهدية": ["المهدية", "بومرداس", "الجم", "أولاد الشامخ", "السواسي",
                "ملولش", "شربان", "هبيرة", "الشابة", "قصور الساف", "سيدي علوان"],
    "المنستير": ["المنستير", "ساحلين", "البقالطة", "جمال", "بنبلة", "زرمدين",
                 "الوردانين", "طبلبة", "قصور هلال", "خنيس", "موناقية"],
    "سوسة": ["سوسة المدينة", "سوسة الجنوبية", "سوسة رياض", "سوسة جوهرة",
             "حمام سوسة", "أكودة", "القلعة الكبرى", "الزاوية القصيبة الثريات",
             "بوفيشة", "النفيضة", "القلعة الصغرى", "سيدي بوعلي", "كندار", "مساكن"],
}

GOV_LIST = list(GOVERNORATES.keys())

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
            username TEXT,
            timestamp TEXT NOT NULL
        )
    """)
    # ترحيل: إضافة عمود username لو ناقص بقاعدة بيانات قديمة
    c.execute("PRAGMA table_info(reports)")
    columns = [row[1] for row in c.fetchall()]
    if "username" not in columns:
        c.execute("ALTER TABLE reports ADD COLUMN username TEXT")
    c.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            user_id INTEGER NOT NULL,
            region TEXT NOT NULL,
            PRIMARY KEY (user_id, region)
        )
    """)
    conn.commit()
    conn.close()


def add_report(region: str, user_id: int, username: str = None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO reports (region, user_id, username, timestamp) VALUES (?, ?, ?, ?)",
        (region, user_id, username, datetime.now().isoformat()),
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


def get_last_user_report_time(region: str, user_id: int):
    """يرجع وقت آخر تبليغ لنفس المستخدم بنفس المنطقة (لمنع التكرار السريع)"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT timestamp FROM reports WHERE region=? AND user_id=? ORDER BY timestamp DESC LIMIT 1",
        (region, user_id),
    )
    row = c.fetchone()
    conn.close()
    return datetime.fromisoformat(row[0]) if row else None


def get_stats():
    """إحصائيات عامة لأمر /health"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM reports")
    total_reports = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM subscriptions")
    total_subs = c.fetchone()[0]
    c.execute("SELECT timestamp FROM reports ORDER BY timestamp DESC LIMIT 1")
    row = c.fetchone()
    last_report = row[0] if row else None
    conn.close()
    return total_reports, total_subs, last_report


def get_recent_reports_with_names(limit: int = 15):
    """آخر التبليغات مع اسم المستخدم - لاستخدام المالك فقط"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT region, username, user_id, timestamp FROM reports ORDER BY timestamp DESC LIMIT ?",
        (limit,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def reset_all_data():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM reports")
    c.execute("DELETE FROM subscriptions")
    conn.commit()
    conn.close()


# ---------- أدوات مساعدة ----------

def governorate_keyboard(action: str):
    """الخطوة 1: عرض قائمة الولايات"""
    buttons = []
    row = []
    for idx, gov in enumerate(GOV_LIST):
        row.append(InlineKeyboardButton(gov, callback_data=f"gov:{action}:{idx}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def delegation_keyboard(action: str, gov_idx: int):
    """الخطوة 2: عرض معتمديات الولاية المختارة"""
    gov_name = GOV_LIST[gov_idx]
    delegations = GOVERNORATES[gov_name]
    buttons = []
    row = []
    for d_idx, delegation in enumerate(delegations):
        row.append(
            InlineKeyboardButton(delegation, callback_data=f"del:{action}:{gov_idx}:{d_idx}")
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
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
        "/health - تأكد إن البوت شغال + إحصائيات عامة\n"
    )
    await update.message.reply_text(text)


async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار ولايتك:", reply_markup=governorate_keyboard("report")
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار ولاية المنطقة اللي تحب تشوف حالتها:",
        reply_markup=governorate_keyboard("status"),
    )


async def subscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار ولايتك للاشتراك بالتنبيهات:",
        reply_markup=governorate_keyboard("sub"),
    )


async def health_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total_reports, total_subs, last_report = get_stats()
    if last_report:
        dt = datetime.fromisoformat(last_report)
        minutes_ago = int((datetime.now() - dt).total_seconds() // 60)
        last_report_text = f"قبل {minutes_ago} دقيقة" if minutes_ago > 0 else "الآن"
    else:
        last_report_text = "لا يوجد تبليغ بعد"

    text = (
        "✅ البوت شغال\n\n"
        f"📊 إجمالي التبليغات: {total_reports}\n"
        f"🔔 إجمالي الاشتراكات: {total_subs}\n"
        f"🕒 آخر تبليغ: {last_report_text}"
    )
    await update.message.reply_text(text)


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != ADMIN_ID:
        await update.message.reply_text("هذا الأمر مخصص لمالك البوت فقط.")
        return
    reset_all_data()
    await update.message.reply_text("تم مسح كل التبليغات والاشتراكات ✅")


async def reports_detail_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != ADMIN_ID:
        await update.message.reply_text("هذا الأمر مخصص لمالك البوت فقط.")
        return
    rows = get_recent_reports_with_names(limit=15)
    if not rows:
        await update.message.reply_text("لا يوجد أي تبليغ حتى الآن.")
        return
    lines = ["آخر 15 تبليغ:"]
    for region, username, uid, ts in rows:
        dt = datetime.fromisoformat(ts)
        name_display = f"@{username}" if username else "غير معروف (بيانات قديمة)"
        lines.append(f"- {region} | {name_display} (ID: {uid}) | {dt.strftime('%Y-%m-%d %H:%M')}")
    await update.message.reply_text("\n".join(lines))


# ---------- التعامل مع الأزرار ----------

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    level = parts[0]  # gov أو del
    action = parts[1]
    user_id = query.from_user.id

    if level == "gov":
        gov_idx = int(parts[2])
        gov_name = GOV_LIST[gov_idx]
        await query.edit_message_text(
            f"ولاية {gov_name} - اختار المعتمدية:",
            reply_markup=delegation_keyboard(action, gov_idx),
        )
        return

    # level == "del" -> اختيار نهائي
    gov_idx = int(parts[2])
    d_idx = int(parts[3])
    gov_name = GOV_LIST[gov_idx]
    delegation = GOVERNORATES[gov_name][d_idx]
    region = f"{gov_name} - {delegation}"

    if action == "report":
        username = query.from_user.username or query.from_user.first_name or "مجهول"
        last_time = get_last_user_report_time(region, user_id)
        if last_time and (datetime.now() - last_time) < timedelta(minutes=REPORT_COOLDOWN_MINUTES):
            remaining = REPORT_COOLDOWN_MINUTES - int((datetime.now() - last_time).total_seconds() // 60)
            await query.edit_message_text(
                f"بلّغت على {region} قبل شوي. استنى تقريبًا {remaining} دقيقة قبل ما تبلّغ مرة ثانية بنفس المنطقة."
            )
            return

        add_report(region, user_id, username)
        await query.edit_message_text(
            f"تم تسجيل تبليغك: انقطاع بـ {region} ✅\nشكرًا على المساهمة!"
        )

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
    app.add_handler(CommandHandler("health", health_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(CommandHandler("reports_detail", reports_detail_command))
    app.add_handler(CallbackQueryHandler(button_callback))

    logger.info("البوت اشتغل...")
    app.run_polling()


if __name__ == "__main__":
    main()
