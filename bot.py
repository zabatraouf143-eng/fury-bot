import os
import random
import sqlite3
import threading
from datetime import datetime
from flask import Flask, jsonify, request
import telebot
from telebot import types

BOT_TOKEN = os.getenv("BOT_TOKEN", "8925665338:AAHMGcJeQTHtvP7H6CmQmVECvWd7rWMcKCs")
PRIMARY_ADMIN_USERNAME = "raouf100K"
PROOF_CHANNEL = "@daliltika"
DETECTED_SITE_URL = (
    os.getenv("PUBLIC_SITE_URL")
    or os.getenv("RENDER_EXTERNAL_URL")
    or "https://your-render-service-url.onrender.com"
).rstrip("/")
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

REQUIRED_CHANNELS = [
    ("قناة 1 📢", "https://t.me/F_ONDRAY_FF", "@F_ONDRAY_FF"),
    ("قناة 2 📢", "https://t.me/shadowxtn", "@shadowxtn"),
    ("قناة 3 📢", "https://t.me/daliltika", "@daliltika"),
    ("قناة 4 📢", "https://t.me/setupvedeo", "@setupvedeo"),
]

LANG_CYCLE = ["fr", "en", "ar"]
LANG_NAMES = {"fr": "الفرنسية 🇫🇷", "en": "الإنجليزية 🇬🇧", "ar": "العربية 🇩🇿"}

# تخفيض أرباح العجلة اليومية بنسبة 30% (الاحتفاظ بـ 70%)
WHEEL_REWARDS = {1: 7, 2: 4, 3: 5, 4: 1, 5: 8, 6: 9, 7: 11, 8: 2, 9: 1, 10: 1}

STORE_OFFERS = {
    "offer_1": {"title": "1 سكواد بوتات زيادة قلوري كلان فري فاير = 60 نقطة 🤖", "cost": 60},
    "offer_2": {"title": "2 سكوادات بوتات زيادة قلوري كلان فري فاير = 100 نقطة 🤖", "cost": 100},
    "offer_3": {"title": "3 سكوادات بوتات زيادة قلوري كلان فري فاير = 150 نقطة 🤖", "cost": 150},
    "offer_4": {"title": "4 سكوادات بوتات قلوري كلان فري فاير = 220 نقطة 🤖", "cost": 220},
}

DEFAULT_SHORT_LINKS = {
    "link_1": f"{DETECTED_SITE_URL}/verify?slot=link_1",
    "link_2": f"{DETECTED_SITE_URL}/verify?slot=link_2",
    "link_3": f"{DETECTED_SITE_URL}/verify?slot=link_3",
    "link_4": f"{DETECTED_SITE_URL}/verify?slot=link_4",
}

UI_TEXT = {
    "ar": {
        "main_menu": "القائمة الرئيسية 📋",
        "lang_btn": "تغيير اللغة",
        "profile_btn": "الملف الشخصي 👤",
        "earn_btn": "تجميع النقاط 🎯",
        "report_btn": "الإبلاغ بمشاكل 🛠️",
        "store_btn": "المتجر 🛒",
        "dev_btn": "لوحة المطورين 🧑‍💻",
        "choose_method": "اختر الطريقة التي تناسبك 🎯",
        "choose_offer": "🛒 اختر العرض الذي يناسبك:",
        "report_msg": "🛠️ إذا كنت تواجه مشكل تواصل مع المطورين:",
        "back_btn": "الرجوع 🔙",
        "refresh_btn": "تحديث 🔄",
    },
    "fr": {
        "main_menu": "Menu principal 📋",
        "lang_btn": "Changer la langue",
        "profile_btn": "Profil 👤",
        "earn_btn": "Gagner des points 🎯",
        "report_btn": "Signaler un problème 🛠️",
        "store_btn": "Boutique 🛒",
        "dev_btn": "Panneau développeurs 🧑‍💻",
        "choose_method": "Choisissez la méthode qui vous convient 🎯",
        "choose_offer": "🛒 Choisissez l'offre qui vous convient :",
        "report_msg": "🛠️ Si vous rencontrez un problème, contactez les développeurs :",
        "back_btn": "Retour 🔙",
        "refresh_btn": "Actualiser 🔄",
    },
    "en": {
        "main_menu": "Main Menu 📋",
        "lang_btn": "Change Language",
        "profile_btn": "Profile 👤",
        "earn_btn": "Earn Points 🎯",
        "report_btn": "Report Issues 🛠️",
        "store_btn": "Store 🛒",
        "dev_btn": "Developers Panel 🧑‍💻",
        "choose_method": "Choose the method that suits you 🎯",
        "choose_offer": "🛒 Choose the offer that suits you:",
        "report_msg": "🛠️ If you face an issue, contact the developers:",
        "back_btn": "Back 🔙",
        "refresh_btn": "Refresh 🔄",
    },
}

user_states = {}
pending_store_orders = {}
DB_PATH = os.getenv("DB_PATH", "bot_data.db")
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()


def init_db():
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, username TEXT DEFAULT '', lang TEXT DEFAULT 'ar',
            points INTEGER DEFAULT 0, referrals_count INTEGER DEFAULT 0, referred_by INTEGER DEFAULT NULL,
            monthly_points INTEGER DEFAULT 0, month_key TEXT DEFAULT '', wheel_count INTEGER DEFAULT 0,
            last_wheel_date TEXT DEFAULT ''
        )
    """)
    cursor.execute("CREATE TABLE IF NOT EXISTS assistants (username TEXT PRIMARY KEY)")
    cursor.execute("CREATE TABLE IF NOT EXISTS short_links (slot_key TEXT PRIMARY KEY, url TEXT NOT NULL)")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS link_claims (
            user_id INTEGER, slot_key TEXT, claim_date TEXT, code TEXT,
            PRIMARY KEY (user_id, slot_key, claim_date)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pending_codes (
            user_id INTEGER, slot_key TEXT, day_key TEXT, code TEXT,
            PRIMARY KEY (user_id, slot_key, day_key)
        )
    """)
    for k, v in DEFAULT_SHORT_LINKS.items():
        cursor.execute("INSERT OR IGNORE INTO short_links (slot_key, url) VALUES (?, ?)", (k, v))
    conn.commit()


init_db()


def current_month_key():
    return datetime.now().strftime("%Y-%m")


def current_day_key():
    return datetime.now().strftime("%Y-%m-%d")


def normalize_username(u):
    return u.strip().lstrip("@").lower() if u else ""


def is_developer(user_id, username):
    uname = normalize_username(username)
    if uname == normalize_username(PRIMARY_ADMIN_USERNAME):
        return True
    if uname:
        cursor.execute("SELECT 1 FROM assistants WHERE LOWER(username) = ?", (uname,))
        if cursor.fetchone():
            return True
    return False


def get_user_lang(user_id):
    cursor.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return row[0] if row and row[0] in UI_TEXT else "ar"


def get_total_users_count():
    cursor.execute("SELECT COUNT(*) FROM users")
    row = cursor.fetchone()
    return row[0] if row else 0


def build_welcome_after_sub_text():
    total_users = get_total_users_count()
    return (
        "اهلا بك في بوت شراء بوتات زيادة ڨلوري كلان فري فاير مجانا، اصدار البوتV2، "
        f"عدد المستخدمين فالبوت هو: <b>{total_users}</b>"
)
def ensure_user(user_id, username="", referrer_id=None):
    uname = normalize_username(username)
    m_key = current_month_key()
    cursor.execute("SELECT user_id, referred_by, month_key FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        valid_ref = None
        if referrer_id and referrer_id != user_id:
            cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (referrer_id,))
            if cursor.fetchone():
                valid_ref = referrer_id
        cursor.execute(
            """
            INSERT INTO users (user_id, username, lang, points, referrals_count, referred_by, monthly_points, month_key)
            VALUES (?, ?, 'ar', 0, 0, ?, 0, ?)
            """,
            (user_id, uname, valid_ref, m_key),
        )
        conn.commit()
    else:
        _, _, old_m_key = row
        updates, params = [], []
        if uname:
            updates.append("username = ?")
            params.append(uname)
        if old_m_key != m_key:
            updates.extend(["monthly_points = 0", "month_key = ?"])
            params.append(m_key)
        if updates:
            params.append(user_id)
            cursor.execute(f"UPDATE users SET {', '.join(updates)} WHERE user_id = ?", params)
            conn.commit()


def add_points(user_id, delta):
    m_key = current_month_key()
    cursor.execute("SELECT points, monthly_points, month_key FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        return
    pts, m_pts, old_m = row
    if old_m != m_key:
        m_pts = 0
    new_pts = max(0, pts + delta)
    new_m_pts = max(0, m_pts + delta) if delta > 0 else m_pts
    cursor.execute(
        "UPDATE users SET points = ?, monthly_points = ?, month_key = ? WHERE user_id = ?",
        (new_pts, new_m_pts, m_key, user_id),
    )
    conn.commit()


def check_all_channels_subscribed(user_id):
    for _, _, chat_ref in REQUIRED_CHANNELS:
        try:
            member = bot.get_chat_member(chat_ref, user_id)
            if member.status in ("left", "kicked", "restricted"):
                if member.status == "restricted" and getattr(member, "is_member", False):
                    continue
                return False
        except Exception:
            return False
    return True


def reward_referrer_if_eligible(user_id):
    cursor.execute("SELECT referred_by FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row or not row[0]:
        return
    ref_id = row[0]
    marker_slot = f"ref_bonus_{user_id}"
    cursor.execute("SELECT 1 FROM link_claims WHERE user_id = ? AND slot_key = ?", (ref_id, marker_slot))
    if cursor.fetchone():
        return
    cursor.execute(
        "INSERT OR IGNORE INTO link_claims (user_id, slot_key, claim_date, code) VALUES (?, ?, ?, ?)",
        (ref_id, marker_slot, current_day_key(), "REF5"),
    )
    cursor.execute("UPDATE users SET referrals_count = referrals_count + 1 WHERE user_id = ?", (ref_id,))
    add_points(ref_id, 5)
    conn.commit()
    try:
        bot.send_message(ref_id, "🎉 انضم صديق عبر رابط إحالتك واشترك في القنوات! تمت إضافة <b>5 نقاط</b> إلى رصيدك.")
    except Exception:
        pass


def build_subscribe_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for label, url, _ in REQUIRED_CHANNELS:
        kb.add(types.InlineKeyboardButton(label, url=url))
    kb.add(types.InlineKeyboardButton("تحقق من الاشتراك ✅", callback_data="verify_sub"))
    return kb


def build_main_menu_keyboard(user_id, username):
    lang_code = get_user_lang(user_id)
    tr = UI_TEXT[lang_code]
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(f"{tr['lang_btn']} ({LANG_NAMES[lang_code]}) 🌐", callback_data="cycle_lang"))
    kb.add(types.InlineKeyboardButton(tr["profile_btn"], callback_data="profile"))
    kb.add(types.InlineKeyboardButton(tr["earn_btn"], callback_data="earn_menu"))
    kb.add(types.InlineKeyboardButton(tr["report_btn"], callback_data="report_menu"))
    kb.add(types.InlineKeyboardButton(tr["store_btn"], callback_data="store_menu"))
    if is_developer(user_id, username):
        kb.add(types.InlineKeyboardButton(tr["dev_btn"], callback_data="dev_panel"))
    return kb


def send_subscribe_prompt(chat_id, text_prefix="اشترك في القنوات التالية أولاً للمتابعة 👇"):
    bot.send_message(chat_id, text_prefix, reply_markup=build_subscribe_keyboard())


def send_main_menu(chat_id, user_id, username, header=None):
    user_states.pop(user_id, None)
    tr = UI_TEXT[get_user_lang(user_id)]
    bot.send_message(chat_id, header or tr["main_menu"], reply_markup=build_main_menu_keyboard(user_id, username))


@bot.message_handler(commands=["start"])
def handle_start(message):
    user_id = message.from_user.id
    username = message.from_user.username or ""
    parts = message.text.split()
    ref_id = None
    if len(parts) > 1 and parts[1].startswith("ref_"):
        try:
            ref_id = int(parts[1].replace("ref_", ""))
        except ValueError:
            ref_id = None
    ensure_user(user_id, username, referrer_id=ref_id)
    user_states.pop(user_id, None)
    if check_all_channels_subscribed(user_id):
        reward_referrer_if_eligible(user_id)
        send_main_menu(message.chat.id, user_id, username, build_welcome_after_sub_text())
    else:
        send_subscribe_prompt(
            message.chat.id,
            "اشترك في قنوات التلغرام التالية ثم اضغط على <b>تحقق من الاشتراك ✅</b> 👇",
        )


def render_profile_text(user_id):
    ensure_user(user_id)
    m_key = current_month_key()
    cursor.execute(
        "SELECT points, referrals_count, monthly_points, month_key FROM users WHERE user_id = ?",
        (user_id,),
    )
    points, refs, m_pts, old_m = cursor.fetchone()
    if old_m != m_key:
        m_pts = 0
        cursor.execute("UPDATE users SET monthly_points = 0, month_key = ? WHERE user_id = ?", (m_key, user_id))
        conn.commit()
    return (
        "👤 <b>الملف الشخصي</b>\n\n"
        f"1️⃣ عدد نقاطك: <b>{points}</b>\n"
        f"2️⃣ آيدي حسابك في البوت: <code>{user_id}</code>\n"
        f"3️⃣ عدد الأشخاص المنضمين عبر رابط الإحالة الخاص بك: <b>{refs}</b>\n"
        f"4️⃣ عدد النقاط التي جمعتها في الشهر: <b>{m_pts}</b>"
    )


def build_profile_keyboard(user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(tr["refresh_btn"], callback_data="profile_refresh"),
        types.InlineKeyboardButton(tr["back_btn"], callback_data="back_main"),
    )
    return kb


def build_earn_menu_keyboard(user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("الطريقة 1 👥", callback_data="method_1"),
        types.InlineKeyboardButton("الطريقة رقم 2 🎡", callback_data="method_2"),
        types.InlineKeyboardButton("تجميع نقاط عبر اختصار الروابط 🔗", callback_data="method_3"),
        types.InlineKeyboardButton(tr["back_btn"], callback_data="back_main"),
    )
    return kb


def render_method1_text(user_id):
    ensure_user(user_id)
    cursor.execute("SELECT referrals_count, points FROM users WHERE user_id = ?", (user_id,))
    refs, pts = cursor.fetchone()
    bot_info = bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
    return (
        "👥 <b>الطريقة 1 - الإحالة</b>\n\n"
        "شارك رابط الإحالة الخاص بك، وكل شخص ينضم ويشترك في القنوات الرئيسية تحصل أنت على <b>5 نقاط</b>، "
        "وأي شخص يشارك البوت فعلاً يضيف <b>5 نقاط</b>.\n\n"
        f"🔗 رابط الإحالة الخاص بك:\n<code>{ref_link}</code>\n\n"
        f"👥 عدد الأشخاص المنضمين: <b>{refs}</b>\n"
        f"💰 إجمالي النقاط: <b>{pts}</b>"
    )


def render_method2_text(user_id):
    ensure_user(user_id)
    today = current_day_key()
    cursor.execute("SELECT wheel_count, last_wheel_date FROM users WHERE user_id = ?", (user_id,))
    w_count, last_date = cursor.fetchone()
    used_today = 1 if last_date == today else 0
    return (
        "🎡 <b>الطريقة رقم 2 - عجلة الحظ</b>\n\n"
        "قم بتجربة حظك مرة كل <b>24 ساعة</b>.\n"
        f"📊 محاولات اليوم: <b>{used_today}/1</b>\n"
        f"🔢 عدد مرات التدوير السابقة: <b>{w_count}</b>"
      )
def build_method2_keyboard(user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("تدوير العجلة 🎰", callback_data="spin_wheel"))
    kb.add(types.InlineKeyboardButton(tr["back_btn"], callback_data="earn_menu"))
    return kb


def build_short_links_keyboard(user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    kb = types.InlineKeyboardMarkup(row_width=1)
    for idx in range(1, 5):
        kb.add(types.InlineKeyboardButton(f"رابط اختصار {idx} 🔗", callback_data=f"short_slot_link_{idx}"))
    kb.add(types.InlineKeyboardButton(tr["back_btn"], callback_data="earn_menu"))
    return kb


def build_report_keyboard(user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("@raouf100K 👨‍💻", url="https://t.me/raouf100K"),
        types.InlineKeyboardButton("@shad6w66 👨‍💻", url="https://t.me/shad6w66"),
        types.InlineKeyboardButton(tr["back_btn"], callback_data="back_main"),
    )
    return kb


def build_store_keyboard(user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, offer in STORE_OFFERS.items():
        kb.add(types.InlineKeyboardButton(offer["title"], callback_data=f"buy_{key}"))
    kb.add(types.InlineKeyboardButton(tr["back_btn"], callback_data="back_main"))
    return kb


def build_dev_panel_keyboard(user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("إضافة مساعد ➕", callback_data="dev_add_assistant"),
        types.InlineKeyboardButton("إزالة مساعد ➖", callback_data="dev_remove_assistant"),
        types.InlineKeyboardButton("البحث عن مستخدم عبر آيدي 🔎", callback_data="dev_search_user"),
        types.InlineKeyboardButton("تعطيل / تعديل الروابط 🔗", callback_data="dev_manage_links"),
        types.InlineKeyboardButton("إضافة منشور 📢", callback_data="dev_broadcast"),
        types.InlineKeyboardButton(tr["back_btn"], callback_data="back_main"),
    )
    return kb


def get_or_create_user_code(target_uid, slot_key):
    today = current_day_key()
    cursor.execute("SELECT code FROM pending_codes WHERE user_id = ? AND slot_key = ? AND day_key = ?", (target_uid, slot_key, today))
    row = cursor.fetchone()
    if row:
        return row[0]
    code = f"CODE-{random.randint(100000, 999999)}"
    cursor.execute("INSERT OR REPLACE INTO pending_codes (user_id, slot_key, day_key, code) VALUES (?, ?, ?, ?)", (target_uid, slot_key, today, code))
    conn.commit()
    return code


def resolve_slot_url(slot_key):
    cursor.execute("SELECT url FROM short_links WHERE slot_key = ?", (slot_key,))
    row = cursor.fetchone()
    url = row[0] if row and row[0] else f"{DETECTED_SITE_URL}/verify?slot={slot_key}"
    if "your-render-service-url.onrender.com" in url and DETECTED_SITE_URL != "https://your-render-service-url.onrender.com":
        url = f"{DETECTED_SITE_URL}/verify?slot={slot_key}"
    return url


def broadcast_message_to_all(source_chat_id, source_message_id):
    cursor.execute("SELECT user_id FROM users")
    uids = [r[0] for r in cursor.fetchall()]
    sent_count = 0
    for uid in uids:
        try:
            bot.copy_message(uid, source_chat_id, source_message_id)
            sent_count += 1
        except Exception:
            pass
    return sent_count


@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    user_id = call.from_user.id
    username = call.from_user.username or ""
    ensure_user(user_id, username)
    data = call.data
    tr = UI_TEXT[get_user_lang(user_id)]
    if data == "verify_sub":
        if check_all_channels_subscribed(user_id):
            reward_referrer_if_eligible(user_id)
            bot.answer_callback_query(call.id, "تم التحقق من الاشتراك بنجاح ✅")
            try:
                bot.delete_message(call.message.chat.id, call.message.message_id)
            except Exception:
                pass
            send_main_menu(call.message.chat.id, user_id, username, build_welcome_after_sub_text())
        else:
            bot.answer_callback_query(call.id, "لم تشترك في جميع القنوات بعد ❌", show_alert=True)
        return
    if not check_all_channels_subscribed(user_id):
        bot.answer_callback_query(call.id, "اشترك في القنوات أولاً ⚠️", show_alert=True)
        send_subscribe_prompt(call.message.chat.id)
        return
    if data.startswith("ch_order_"):
        parts = data.split("_")
        action, order_id = parts[2], "_".join(parts[3:])
        order = pending_store_orders.get(order_id)
        if not order:
            bot.answer_callback_query(call.id, "انتهت صلاحية هذا الطلب أو تمت معالجته.", show_alert=True)
            return
        buyer_id = order["buyer_id"]
        offer_title = order["offer_title"]
        cost = order["cost"]
        if action == "confirm":
            cursor.execute("SELECT points FROM users WHERE user_id = ?", (buyer_id,))
            urow = cursor.fetchone()
            if not urow or urow[0] < cost:
                bot.answer_callback_query(call.id, "نقاط المستخدم غير كافية الآن ❌", show_alert=True)
                return
            add_points(buyer_id, -cost)
            pending_store_orders.pop(order_id, None)
            bot.answer_callback_query(call.id, "تم تأكيد العملية وخصم النقاط ✅", show_alert=True)
            try:
                bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            except Exception:
                pass
            bot.send_message(buyer_id, "✅ تم ارسال طلبك وتم خصم النقاط من حسابك، ارسل صورة للمطور @raouf100K او المطور @shad6w66 لنشرها في قناة دليل الثقة.")
        elif action == "cancel":
            pending_store_orders.pop(order_id, None)
            bot.answer_callback_query(call.id, "تم إلغاء العملية ❌", show_alert=True)
            try:
                bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            except Exception:
                pass
            bot.send_message(buyer_id, "❌ تعذر اكمال عملية الشراء في هذا الوقت، يرجى المحاولة لاحقا بعد بضع دقائق.")
        return
    if data == "back_main":
        user_states.pop(user_id, None)
        bot.edit_message_text(tr["main_menu"], call.message.chat.id, call.message.message_id, reply_markup=build_main_menu_keyboard(user_id, username))
        return
    if data == "cycle_lang":
        curr = get_user_lang(user_id)
        nxt = LANG_CYCLE[(LANG_CYCLE.index(curr) + 1) % len(LANG_CYCLE)]
        cursor.execute("UPDATE users SET lang = ? WHERE user_id = ?", (nxt, user_id))
        conn.commit()
        nxt_tr = UI_TEXT[nxt]
        bot.answer_callback_query(call.id, f"{nxt_tr['lang_btn']}: {LANG_NAMES[nxt]}")
        bot.edit_message_text(f"{nxt_tr['lang_btn']}: <b>{LANG_NAMES[nxt]}</b> ✅\n{nxt_tr['main_menu']}", call.message.chat.id, call.message.message_id, reply_markup=build_main_menu_keyboard(user_id, username))
        return
    if data in ("profile", "profile_refresh"):
        if data == "profile_refresh":
            bot.answer_callback_query(call.id, f"{tr['refresh_btn']}")
        bot.edit_message_text(render_profile_text(user_id), call.message.chat.id, call.message.message_id, reply_markup=build_profile_keyboard(user_id))
        return
    if data == "earn_menu":
        user_states.pop(user_id, None)
        bot.edit_message_text(tr["choose_method"], call.message.chat.id, call.message.message_id, reply_markup=build_earn_menu_keyboard(user_id))
        return
    if data == "method_1":
        bot.edit_message_text(render_method1_text(user_id), call.message.chat.id, call.message.message_id, reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton(tr["back_btn"], callback_data="earn_menu")))
        return
    if data == "method_2":
        bot.edit_message_text(render_method2_text(user_id), call.message.chat.id, call.message.message_id, reply_markup=build_method2_keyboard(user_id))
        return
    if data == "spin_wheel":
        today = current_day_key()
        cursor.execute("SELECT wheel_count, last_wheel_date FROM users WHERE user_id = ?", (user_id,))
        w_count, last_date = cursor.fetchone()
        if last_date == today:
            bot.answer_callback_query(call.id, "لقد استخدمت محاولتك اليوم، عد بعد 24 ساعة ⏳", show_alert=True)
            return
        new_count = w_count + 1
        reward = WHEEL_REWARDS.get(new_count, 4)
        cursor.execute("UPDATE users SET wheel_count = ?, last_wheel_date = ? WHERE user_id = ?", (new_count, today, user_id))
        add_points(user_id, reward)
        conn.commit()
        bot.answer_callback_query(call.id, f"مبروك! ربحت {reward} نقطة 🎰", show_alert=True)
        bot.edit_message_text(f"🎰 <b>نتيجة تدوير العجلة</b>\n\nرقم المحاولة الإجمالية: <b>{new_count}</b>\nالجائزة: <b>{reward}</b> نقطة ✅\n\n" + render_method2_text(user_id), call.message.chat.id, call.message.message_id, reply_markup=build_method2_keyboard(user_id))
        return
    if data == "method_3":
        user_states.pop(user_id, None)
        bot.edit_message_text("🔗 <b>تجميع نقاط عبر اختصار الروابط</b>\n\nاختر أحد الأزرار الأربعة أدناه (كل زر متاح مرة واحدة كل 24 ساعة وتمنحك كل عملية <b>10 نقاط</b>):", call.message.chat.id, call.message.message_id, reply_markup=build_short_links_keyboard(user_id))
        return
    if data.startswith("short_slot_link_"):
        slot_key = data.replace("short_slot_link_", "")
        today = current_day_key()
        cursor.execute("SELECT code FROM link_claims WHERE user_id = ? AND slot_key = ? AND claim_date = ?", (user_id, slot_key, today))
        if cursor.fetchone():
            bot.answer_callback_query(call.id, "لقد استخدمت هذا الزر اليوم، يمكنك استخدامه مرة أخرى بعد 24 ساعة ⏳", show_alert=True)
            return
        short_url = resolve_slot_url(slot_key)
        user_states[user_id] = {"step": "waiting_code_submit", "slot_key": slot_key}
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(types.InlineKeyboardButton("الدخول للموقع 🌐", url=short_url), types.InlineKeyboardButton(tr["back_btn"], callback_data="method_3"))
        bot.edit_message_text("🔗 اختصر الرابط واحصل على كود، انسخه وأرسله للبوت للحصول على <b>10 نقاط</b>.\n\nاضغط على <b>الدخول للموقع 🌐</b> في الأعلى، أدخل آيدي حسابك في الصفحة لتظهر لك الكود، ثم انسخه وأرسله هنا في الدردشة:", call.message.chat.id, call.message.message_id, reply_markup=kb)
        return
    if data == "report_menu":
        bot.edit_message_text(tr["report_msg"], call.message.chat.id, call.message.message_id, reply_markup=build_report_keyboard(user_id))
        return
    if data == "store_menu":
        user_states.pop(user_id, None)
        bot.edit_message_text(tr["choose_offer"], call.message.chat.id, call.message.message_id, reply_markup=build_store_keyboard(user_id))
        return
    if data.startswith("buy_offer_"):
        offer_key = data.replace("buy_", "")
        offer = STORE_OFFERS.get(offer_key)
        if not offer:
            return
        cursor.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
        urow = cursor.fetchone()
        user_pts = urow[0] if urow else 0
        if user_pts < offer["cost"]:
            bot.answer_callback_query(call.id, "نقاطك لا تكفي ❌", show_alert=True)
            bot.edit_message_text("❌ نقاطك لا تكفي لشراء هذا العرض.", call.message.chat.id, call.message.message_id, reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton(tr["back_btn"], callback_data="store_menu")))
            return
        user_states[user_id] = {"step": "store_guild_id", "offer_title": offer["title"], "cost": offer["cost"]}
        bot.edit_message_text(f"✅ لقد اخترت العرض: <b>{offer['title']}</b>\n\nأدخل المعلومات التالية:\n1️⃣ آيدي رابطتك", call.message.chat.id, call.message.message_id)
        return
    if data == "store_confirm_send":
        st = user_states.get(user_id)
        if not st or st.get("step") != "store_confirm":
            return
        order_id = f"ord_{user_id}_{random.randint(1000, 9999)}"
        pending_store_orders[order_id] = {"buyer_id": user_id, "offer_title": st["offer_title"], "cost": st["cost"], "guild_id": st["guild_id"], "server": st["server"]}
        user_states.pop(user_id, None)
        bot.edit_message_text("شكرا على ثقتك بنا شوف يتم تسليم طلبك في اقرب وقت ((ادا لم يصلك طلب النقاط سوف تبقى محفوضة عندك ))", call.message.chat.id, call.message.message_id)
        ch_kb = types.InlineKeyboardMarkup(row_width=2)
        ch_kb.add(types.InlineKeyboardButton("تأكيد العملية ✅", callback_data=f"ch_order_confirm_{order_id}"), types.InlineKeyboardButton("إلغاء العملية ❌", callback_data=f"ch_order_cancel_{order_id}"))
        try:
            bot.send_message(PROOF_CHANNEL, f"شخص يحاول استبدال نقاطه وهذا هو العرض الذي يريده: <b>{pending_store_orders[order_id]['offer_title']}</b>\nوهذه هي معلومات الطلب:\n1️⃣ آيدي الرابطة هو: <code>{pending_store_orders[order_id]['guild_id']}</code>\n2️⃣ السرفر: <b>{pending_store_orders[order_id]['server']}</b>", reply_markup=ch_kb)
        except Exception:
            pass
        return
    if data == "store_cancel_order":
        user_states.pop(user_id, None)
        bot.edit_message_text("❌ تم إلغاء العملية.", call.message.chat.id, call.message.message_id, reply_markup=build_store_keyboard(user_id))
        return
    if data == "dev_panel":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "هذا القسم مخصص للمطورين فقط 🔒", show_alert=True)
            return
        user_states.pop(user_id, None)
        bot.edit_message_text(tr["dev_btn"], call.message.chat.id, call.message.message_id, reply_markup=build_dev_panel_keyboard(user_id))
        return
    if data == "dev_add_assistant":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        cursor.execute("SELECT username FROM assistants")
        rows = [r[0] for r in cursor.fetchall()]
        list_text = "\n".join([f"• @{u}" for u in rows]) if rows else "لا يوجد مساعدون حالياً."
        user_states[user_id] = {"step": "dev_add_assistant"}
        bot.edit_message_text(f"➕ <b>إضافة مساعد</b>\n\nعدد المطورين المساعدين معك في البوت: <b>{len(rows)}</b>\n{list_text}\n\nأدخل يوزرنيم المطور الجديد لمنحه صلاحية الدخول إلى لوحة المطورين وكامل صلاحياتها:", call.message.chat.id, call.message.message_id, reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton(tr["back_btn"], callback_data="dev_panel")))
        return
    if data == "dev_remove_assistant":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        cursor.execute("SELECT username FROM assistants")
        rows = [r[0] for r in cursor.fetchall()]
        list_text = "\n".join([f"• @{u}" for u in rows]) if rows else "لا يوجد مساعدون حالياً."
        user_states[user_id] = {"step": "dev_remove_assistant"}
        bot.edit_message_text(f"➖ <b>إزالة مساعد</b>\n\nعدد المطورين المساعدين معك في البوت: <b>{len(rows)}</b>\n{list_text}\n\nأدخل يوزرنيم المساعد الذي تريد إزالته من لوحة المطورين:", call.message.chat.id, call.message.message_id, reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton(tr["back_btn"], callback_data="dev_panel")))
        return
    if data == "dev_search_user":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        user_states[user_id] = {"step": "dev_search_uid"}
        bot.edit_message_text("🔎 <b>البحث عن مستخدم عبر آيدي</b>\n\nأرسل آيدي المستخدم (ID) الآن:", call.message.chat.id, call.message.message_id, reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton(tr["back_btn"], callback_data="dev_panel")))
        return
    if data == "dev_manage_links":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        kb = types.InlineKeyboardMarkup(row_width=1)
        for idx in range(1, 5):
            kb.add(types.InlineKeyboardButton(f"رابط اختصار {idx} 🔗", callback_data=f"dev_edit_slot_link_{idx}"))
        kb.add(types.InlineKeyboardButton(tr["back_btn"], callback_data="dev_panel"))
        bot.edit_message_text("🔗 <b>تعطيل / تعديل الروابط</b>\n\nاختر أحد الأزرار الأربعة لعرض رابطه الحالي أو تعديله:", call.message.chat.id, call.message.message_id, reply_markup=kb)
        return
    if data.startswith("dev_edit_slot_link_"):
        if not is_developer(user_id, username):
            return
        slot_key = data.replace("dev_edit_slot_link_", "")
        curr_url = resolve_slot_url(slot_key)
        user_states[user_id] = {"step": "dev_set_link_url", "slot_key": slot_key}
        bot.edit_message_text(f"🔗 الرابط الحالي لزر <b>{slot_key}</b>:\n<code>{curr_url}</code>\n\nأرسل الرابط الجديد الآن ليتم استبداله مباشرة:", call.message.chat.id, call.message.message_id, reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton(tr["back_btn"], callback_data="dev_manage_links")))
        return
    if data == "dev_broadcast":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        user_states[user_id] = {"step": "dev_waiting_post"}
        bot.edit_message_text("📢 <b>إضافة منشور</b>\n\nأدخل منشورك الآن (فيديو، صورة، رسالة، تسجيل صوتي، ملف، رابط، أو أي شيء) ثم اضغط إرسال:", call.message.chat.id, call.message.message_id, reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton(tr["back_btn"], callback_data="dev_panel")))
        return
    if data == "dev_send_post_now":
        if not is_developer(user_id, username):
            return
        st = user_states.get(user_id)
        if not st or st.get("step") != "dev_confirm_post":
            return
        count_sent = broadcast_message_to_all(st["src_chat_id"], st["src_msg_id"])
        user_states.pop(user_id, None)
        bot.edit_message_text(f"✅ تم نشر المنشور بنجاح إلى <b>{count_sent}</b> مستخدم.", call.message.chat.id, call.message.message_id, reply_markup=build_dev_panel_keyboard(user_id))
        return


def send_target_user_card(chat_id, target_uid, user_id=None):
    tr = UI_TEXT[get_user_lang(user_id) if user_id else "ar"]
    cursor.execute("SELECT user_id, username, points, referrals_count FROM users WHERE user_id = ?", (target_uid,))
    row = cursor.fetchone()
    if not row:
        bot.send_message(chat_id, "❌ لم يتم العثور على مستخدم بهذا الآيدي.")
        return
    uid, uname, pts, refs = row
    uname_disp = f"@{uname}" if uname else "غير متوفر"
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(tr["back_btn"], callback_data="dev_panel"))
    bot.send_message(chat_id, f"✅ <b>تم العثور على المستخدم</b>\n\n• الآيدي: <code>{uid}</code>\n• اليوزرنيم: {uname_disp}\n• عدد نقاطه: <b>{pts}</b>\n• عدد الأشخاص المنضمين عبر رابط الإحالة: <b>{refs}</b>", reply_markup=kb)


@bot.message_handler(content_types=["text", "photo", "video", "audio", "voice", "document", "animation", "sticker", "video_note"])
def handle_messages(message):
    user_id = message.from_user.id
    username = message.from_user.username or ""
    ensure_user(user_id, username)
    text = (message.text or "").strip()
    state = user_states.get(user_id)
    if not state:
        return
    step = state.get("step")
    if step == "store_guild_id":
        if not text:
            bot.send_message(message.chat.id, "⚠️ أرسل آيدي رابطتك.")
            return
        state["guild_id"] = text
        state["step"] = "store_server"
        bot.send_message(message.chat.id, "2️⃣ أدخل السرفر:")
        return
    if step == "store_server":
        if not text:
            bot.send_message(message.chat.id, "⚠️ أرسل السرفر.")
            return
        state["server"] = text
        state["step"] = "store_confirm"
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton("تأكيد ✅", callback_data="store_confirm_send"), types.InlineKeyboardButton("إلغاء ❌", callback_data="store_cancel_order"))
        bot.send_message(message.chat.id, f"هل أنت متأكد؟\n• العرض: <b>{state['offer_title']}</b>\n• 1️⃣ آيدي رابطتك: <code>{state['guild_id']}</code>\n• 2️⃣ السرفر: <b>{state['server']}</b>", reply_markup=kb)
        return
    if step == "waiting_code_submit":
        slot_key = state.get("slot_key")
        today = current_day_key()
        cursor.execute("SELECT code FROM pending_codes WHERE user_id = ? AND slot_key = ? AND day_key = ?", (user_id, slot_key, today))
        p_row = cursor.fetchone()
        if not p_row or text != p_row[0]:
            bot.send_message(message.chat.id, "❌ الكود غير مطابق، أدخل آيدي حسابك في الصفحة أولاً ثم انسخ الكود الصحيح وأرسله هنا.")
            return
        cursor.execute("SELECT 1 FROM link_claims WHERE user_id = ? AND slot_key = ? AND claim_date = ?", (user_id, slot_key, today))
        if cursor.fetchone():
            user_states.pop(user_id, None)
            bot.send_message(message.chat.id, "⏳ تم استخدام هذا الزر اليوم بالفعل.")
            return
        cursor.execute("INSERT INTO link_claims (user_id, slot_key, claim_date, code) VALUES (?, ?, ?, ?)", (user_id, slot_key, today, text))
        add_points(user_id, 10)
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(message.chat.id, "🎉 تم التحقق من الكود بنجاح! تمت إضافة <b>10 نقاط</b> إلى حسابك.", reply_markup=build_short_links_keyboard(user_id))
        return
    if not is_developer(user_id, username):
        user_states.pop(user_id, None)
        return
    if step == "dev_waiting_post":
        user_states[user_id] = {"step": "dev_confirm_post", "src_chat_id": message.chat.id, "src_msg_id": message.message_id}
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(types.InlineKeyboardButton("إرسال المنشور 📤", callback_data="dev_send_post_now"), types.InlineKeyboardButton("الرجوع 🔙", callback_data="dev_panel"))
        bot.send_message(message.chat.id, "تم استلام المنشور، اضغط على <b>إرسال المنشور 📤</b> لنشره لجميع المستخدمين:", reply_markup=kb)
        return
    if step == "dev_add_assistant":
        target_u = normalize_username(text)
        if not target_u:
            bot.send_message(message.chat.id, "⚠️ أدخل يوزرنيم صحيحاً.")
            return
        cursor.execute("INSERT OR IGNORE INTO assistants (username) VALUES (?)", (target_u,))
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(message.chat.id, f"✅ تم منح <code>@{target_u}</code> صلاحية الدخول إلى لوحة المطورين وكامل صلاحياتها.", reply_markup=build_dev_panel_keyboard(user_id))
        return
    if step == "dev_remove_assistant":
        target_u = normalize_username(text)
        cursor.execute("DELETE FROM assistants WHERE LOWER(username) = ?", (target_u,))
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(message.chat.id, f"🗑️ تم إزالة <code>@{target_u}</code> من قائمة المساعدين.", reply_markup=build_dev_panel_keyboard(user_id))
        return
    if step == "dev_search_uid":
        try:
            target_uid = int(text)
        except ValueError:
            bot.send_message(message.chat.id, "⚠️ أرسل آيدي رقمياً صحيحاً.")
            return
        user_states.pop(user_id, None)
        send_target_user_card(message.chat.id, target_uid, user_id)
        return
    if step == "dev_set_link_url":
        slot_key = state.get("slot_key")
        if not (text.startswith("http://") or text.startswith("https://")):
            bot.send_message(message.chat.id, "⚠️ يجب أن يبدأ الرابط بـ http:// أو https://")
            return
        cursor.execute("INSERT OR REPLACE INTO short_links (slot_key, url) VALUES (?, ?)", (slot_key, text))
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(message.chat.id, f"✅ تم تحديث رابط <b>{slot_key}</b> إلى:\n<code>{text}</code>", reply_markup=build_dev_panel_keyboard(user_id))
        return


web_app = Flask(__name__)


@web_app.route("/")
def home():
    return "Bot is alive!"


@web_app.route("/verify", methods=["GET"])
def verify_page():
    slot = request.args.get("slot", "link_1")
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>توليد الكود</title></head><body style="font-family:sans-serif;text-align:center;padding:30px"><h2>أدخل آيدي حسابك في البوت</h2><input id="uid" type="number" placeholder="أدخل ID" style="padding:10px;font-size:16px"><br><br><button onclick="getCode()" style="padding:10px 20px;font-size:16px">طلب الكود</button><p id="res" style="font-size:20px;font-weight:bold;margin-top:20px"></p><script>async function getCode(){{const uid=document.getElementById('uid').value;const r=await fetch('/api/code?user_id='+uid+'&slot={slot}');const d=await r.json();document.getElementById('res').innerText=d.code||d.error;}}</script></body></html>"""
    return html


@web_app.route("/api/code", methods=["GET"])
def api_get_code():
    slot = request.args.get("slot", "link_1")
    try:
        target_uid = int(request.args.get("user_id", "0"))
    except ValueError:
        return jsonify({"error": "آيدي غير صالح"}), 400
    cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (target_uid,))
    if not cursor.fetchone():
        return jsonify({"error": "المستخدم غير مسجل في البوت"}), 404
    code = get_or_create_user_code(target_uid, slot)
    return jsonify({"code": code})


def run_web():
    web_app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))


if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    print("Bot is running...")
    bot.infinity_polling(skip_pending=True)
      
