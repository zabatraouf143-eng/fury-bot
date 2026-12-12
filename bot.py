import os
import random
import sqlite3
import threading
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string
import telebot
from telebot import types

BOT_TOKEN = os.getenv("BOT_TOKEN", "8925665338:AAHMGcJeQTHtvP7H6CmQmVECvWd7rWMcKCs")
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

PRIMARY_ADMIN_USERNAME = "raouf100K"

REQUIRED_CHANNELS = [
    ("قناة 1 📢", "https://t.me/F_ONDRAY_FF", "@F_ONDRAY_FF"),
    ("قناة 2 📢", "https://t.me/shadowxtn", "@shadowxtn"),
    ("قناة 3 📢", "https://t.me/daliltika", "@daliltika"),
    ("قناة 4 📢", "https://t.me/setupvedeo", "@setupvedeo"),
]

LANG_CYCLE = ["fr", "en", "ar"]
LANG_NAMES = {
    "fr": "الفرنسية 🇫🇷",
    "en": "الإنجليزية 🇬🇧",
    "ar": "العربية 🇩🇿",
}

WHEEL_REWARDS = {
    1: 10,
    2: 5,
    3: 7,
    4: 1,
    5: 11,
    6: 13,
    7: 15,
    8: 3,
    9: 2,
    10: 2,
}

STORE_OFFERS = {
    "offer_1": {
        "title": "1 سكواد بوتات زيادة قلوري كلان فري فاير = 60 نقطة 🤖",
        "cost": 60,
    },
    "offer_2": {
        "title": "2 سكوادات بوتات زيادة قلوري كلان فري فاير = 100 نقطة 🤖",
        "cost": 100,
    },
    "offer_3": {
        "title": "3 سكوادات بوتات زيادة قلوري كلان فري فاير = 150 نقطة 🤖",
        "cost": 150,
    },
    "offer_4": {
        "title": "4 سكوادات بوتات قلوري كلان فري فاير = 220 نقطة 🤖",
        "cost": 220,
    },
}

DEFAULT_SHORT_LINKS = {
    "link_1": "https://example.com/short-1",
    "link_2": "https://example.com/short-2",
    "link_3": "https://example.com/short-3",
    "link_4": "https://example.com/short-4",
}

CLAIM_PAGE_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>الحصول على كود النقاط</title>
  <style>
    body { font-family: Tahoma, Arial, sans-serif; background: #0f172a; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; }
    .card { background: #1e293b; padding: 24px; border-radius: 16px; width: 92%; max-width: 390px; text-align: center; box-shadow: 0 12px 30px rgba(0,0,0,0.45); }
    input { width: 100%; padding: 12px; margin: 14px 0; border-radius: 10px; border: 1px solid #334155; background: #0f172a; color: #fff; font-size: 16px; box-sizing: border-box; text-align: center; }
    button { width: 100%; padding: 12px; border: none; border-radius: 10px; background: #2563eb; color: #fff; font-size: 16px; font-weight: bold; cursor: pointer; }
    button:hover { background: #1d4ed8; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    .progress-wrap { display: none; width: 100%; height: 14px; background: #0f172a; border-radius: 999px; overflow: hidden; margin-top: 16px; border: 1px solid #334155; }
    .progress-bar { height: 100%; width: 0%; background: linear-gradient(90deg, #2563eb, #10b981); transition: width 0.25s ease; }
    .status-txt { margin-top: 8px; font-size: 13px; color: #cbd5e1; min-height: 20px; }
    .code-box { margin-top: 14px; padding: 14px; background: #064e3b; border: 1px solid #10b981; border-radius: 10px; font-size: 19px; font-weight: bold; color: #a7f3d0; letter-spacing: 1px; }
    .copy-btn { margin-top: 10px; background: #059669; }
    .copy-btn:hover { background: #047857; }
    .err { margin-top: 12px; color: #fca5a5; font-size: 14px; }
  </style>
</head>
<body>
  <div class="card">
    <h3>🔐 تأكيد آيدي حساب البوت</h3>
    <p>أدخل آيدي حسابك في البوت ثم اضغط إرسال:</p>
    <input id="uidInput" type="number" placeholder="أدخل آيدي حسابك في البوت" />
    <button id="sendBtn" onclick="startProcess()">إرسال 📤</button>
    <div id="progWrap" class="progress-wrap"><div id="progBar" class="progress-bar"></div></div>
    <div id="statusTxt" class="status-txt"></div>
    <div id="result"></div>
  </div>
  <script>
    const params = new URLSearchParams(window.location.search);
    const slot = params.get("slot") || "link_1";
    async function startProcess() {
      const uid = document.getElementById("uidInput").value.trim();
      const sendBtn = document.getElementById("sendBtn");
      const progWrap = document.getElementById("progWrap");
      const progBar = document.getElementById("progBar");
      const statusTxt = document.getElementById("statusTxt");
      const resultBox = document.getElementById("result");
      resultBox.innerHTML = "";
      if (!uid) { resultBox.innerHTML = '<div class="err">الرجاء إدخال آيدي حسابك في البوت أولاً.</div>'; return; }
      sendBtn.disabled = true;
      progWrap.style.display = "block";
      progBar.style.width = "15%";
      statusTxt.textContent = "جاري إرسال الآيدي وطلب الكود الخاص بك من البوت...";
      let progress = 15;
      const timer = setInterval(() => {
        if (progress < 85) { progress += 15; progBar.style.width = progress + "%"; }
      }, 220);
      try {
        const res = await fetch("/api/issue-code", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ user_id: Number(uid), slot_key: slot })
        });
        const data = await res.json();
        clearInterval(timer);
        if (!res.ok) {
          progBar.style.width = "0%";
          progWrap.style.display = "none";
          statusTxt.textContent = "";
          sendBtn.disabled = false;
          resultBox.innerHTML = '<div class="err">' + (data.error || "تعذر توليد الكود") + '</div>';
          return;
        }
        progBar.style.width = "100%";
        statusTxt.textContent = "تم استلام الكود الخاص بحسابك بنجاح ✅";
        sendBtn.disabled = false;
        resultBox.innerHTML = '<div class="code-box" id="generatedCodeText">' + data.code + '</div><button class="copy-btn" onclick="copyCode()">نسخ 📋</button><p style="font-size:13px;color:#cbd5e1;margin-top:10px;">انسخ الكود وأرسله إلى البوت للحصول على <b>10 نقاط</b>.</p>';
      } catch (err) {
        clearInterval(timer);
        progWrap.style.display = "none";
        statusTxt.textContent = "";
        sendBtn.disabled = false;
        resultBox.innerHTML = '<div class="err">حدث خطأ في الاتصال بالخادم.</div>';
      }
    }
    function copyCode() {
      const codeEl = document.getElementById("generatedCodeText");
      if (!codeEl) return;
      const code = codeEl.textContent.trim();
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(code).then(() => alert("تم نسخ الكود: " + code)).catch(() => fallbackCopy(code));
      } else { fallbackCopy(code); }
    }
    function fallbackCopy(text) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      alert("تم نسخ الكود: " + text);
    }
  </script>
</body>
</html>
"""

user_states = {}

DB_PATH = os.getenv("DB_PATH", "bot_data.db")
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()


def init_db():
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            lang TEXT DEFAULT 'ar',
            points INTEGER DEFAULT 0,
            referrals_count INTEGER DEFAULT 0,
            referred_by INTEGER DEFAULT NULL,
            monthly_points INTEGER DEFAULT 0,
            month_key TEXT DEFAULT '',
            wheel_count INTEGER DEFAULT 0,
            last_wheel_date TEXT DEFAULT ''
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS assistants (
            username TEXT PRIMARY KEY
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS short_links (
            slot_key TEXT PRIMARY KEY,
            url TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS link_claims (
            user_id INTEGER,
            slot_key TEXT,
            claim_date TEXT,
            code TEXT,
            PRIMARY KEY (user_id, slot_key, claim_date)
        )
    """)
    for k, v in DEFAULT_SHORT_LINKS.items():
        cursor.execute(
            "INSERT OR IGNORE INTO short_links (slot_key, url) VALUES (?, ?)",
            (k, v),
        )
    conn.commit()


init_db()


def current_month_key():
    return datetime.now().strftime("%Y-%m")


def current_day_key():
    return datetime.now().strftime("%Y-%m-%d")


def normalize_username(u):
    if not u:
        return ""
    return u.strip().lstrip("@").lower()


def is_developer(user_id, username):
    uname = normalize_username(username)
    if uname == normalize_username(PRIMARY_ADMIN_USERNAME):
        return True
    if uname:
        cursor.execute("SELECT 1 FROM assistants WHERE LOWER(username) = ?", (uname,))
        if cursor.fetchone():
            return True
    return False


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
        updates = []
        params = []
        if uname:
            updates.append("username = ?")
            params.append(uname)
        if old_m_key != m_key:
            updates.append("monthly_points = 0")
            updates.append("month_key = ?")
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
    cursor.execute(
        "SELECT 1 FROM link_claims WHERE user_id = ? AND slot_key = ?",
        (ref_id, marker_slot),
    )
    if cursor.fetchone():
        return
    cursor.execute(
        "INSERT OR IGNORE INTO link_claims (user_id, slot_key, claim_date, code) VALUES (?, ?, ?, ?)",
        (ref_id, marker_slot, current_day_key(), "REF5"),
    )
    cursor.execute(
        "UPDATE users SET referrals_count = referrals_count + 1 WHERE user_id = ?",
        (ref_id,),
    )
    add_points(ref_id, 5)
    conn.commit()
    try:
        bot.send_message(
            ref_id,
            "🎉 انضم صديق عبر رابط إحالتك واشترك في القنوات! تمت إضافة <b>5 نقاط</b> إلى رصيدك.",
        )
    except Exception:
        pass


def build_subscribe_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for label, url, _ in REQUIRED_CHANNELS:
        kb.add(types.InlineKeyboardButton(label, url=url))
    kb.add(types.InlineKeyboardButton("تحقق من الاشتراك ✅", callback_data="verify_sub"))
    return kb


def build_main_menu_keyboard(user_id, username):
    cursor.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    lang_code = row[0] if row and row[0] in LANG_NAMES else "ar"
    lang_label = f"تغيير اللغة ({LANG_NAMES[lang_code]}) 🌐"
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(lang_label, callback_data="cycle_lang"))
    kb.add(types.InlineKeyboardButton("الملف الشخصي 👤", callback_data="profile"))
    kb.add(types.InlineKeyboardButton("تجميع النقاط 🎯", callback_data="earn_menu"))
    kb.add(types.InlineKeyboardButton("الإبلاغ بمشاكل 🛠️", callback_data="report_menu"))
    kb.add(types.InlineKeyboardButton("المتجر 🛒", callback_data="store_menu"))
    if is_developer(user_id, username):
        kb.add(types.InlineKeyboardButton("لوحة المطورين 🧑‍💻", callback_data="dev_panel"))
    return kb


def send_subscribe_prompt(chat_id, text_prefix="اشترك في القنوات التالية أولاً للمتابعة 👇"):
    bot.send_message(chat_id, text_prefix, reply_markup=build_subscribe_keyboard())


def send_main_menu(chat_id, user_id, username, header="القائمة الرئيسية 📋"):
    user_states.pop(user_id, None)
    bot.send_message(chat_id, header, reply_markup=build_main_menu_keyboard(user_id, username))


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
        send_main_menu(message.chat.id, user_id, username, "أهلاً بك في القائمة الرئيسية 📋")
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
    row = cursor.fetchone()
    points, refs, m_pts, old_m = row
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


def build_profile_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("تحديث 🔄", callback_data="profile_refresh"),
        types.InlineKeyboardButton("الرجوع 🔙", callback_data="back_main"),
    )
    return kb


def build_earn_menu_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("الطريقة 1 👥", callback_data="method_1"),
        types.InlineKeyboardButton("الطريقة رقم 2 🎡", callback_data="method_2"),
        types.InlineKeyboardButton("تجميع نقاط عبر اختصار الروابط 🔗", callback_data="method_3"),
        types.InlineKeyboardButton("الرجوع 🔙", callback_data="back_main"),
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


def build_method2_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("تدوير العجلة 🎰", callback_data="spin_wheel"))
    kb.add(types.InlineKeyboardButton("الرجوع 🔙", callback_data="earn_menu"))
    return kb


def build_short_links_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for idx in range(1, 5):
        kb.add(types.InlineKeyboardButton(f"رابط اختصار {idx} 🔗", callback_data=f"short_slot_link_{idx}"))
    kb.add(types.InlineKeyboardButton("الرجوع 🔙", callback_data="earn_menu"))
    return kb


def build_report_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("@raouf100K 👨‍💻", url="https://t.me/raouf100K"),
        types.InlineKeyboardButton("@shad6w66 👨‍💻", url="https://t.me/shad6w66"),
        types.InlineKeyboardButton("الرجوع 🔙", callback_data="back_main"),
    )
    return kb


def build_store_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, offer in STORE_OFFERS.items():
        kb.add(types.InlineKeyboardButton(offer["title"], callback_data=f"buy_{key}"))
    kb.add(types.InlineKeyboardButton("الرجوع 🔙", callback_data="back_main"))
    return kb


def build_store_confirm_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("@raouf100K 👨‍💻", url="https://t.me/raouf100K"),
        types.InlineKeyboardButton("@shad6w66 👨‍💻", url="https://t.me/shad6w66"),
        types.InlineKeyboardButton("الرجوع 🔙", callback_data="store_menu"),
    )
    return kb


def build_dev_panel_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("إضافة مساعد ➕", callback_data="dev_add_assistant"),
        types.InlineKeyboardButton("إزالة مساعد ➖", callback_data="dev_remove_assistant"),
        types.InlineKeyboardButton("البحث عن مستخدم عبر آيدي 🔎", callback_data="dev_search_user"),
        types.InlineKeyboardButton("تعطيل / تعديل الروابط 🔗", callback_data="dev_manage_links"),
        types.InlineKeyboardButton("الرجوع 🔙", callback_data="back_main"),
    )
    return kb


@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    user_id = call.from_user.id
    username = call.from_user.username or ""
    ensure_user(user_id, username)
    data = call.data

    if data == "verify_sub":
        if check_all_channels_subscribed(user_id):
            reward_referrer_if_eligible(user_id)
            bot.answer_callback_query(call.id, "تم التحقق من الاشتراك بنجاح ✅")
            try:
                bot.delete_message(call.message.chat.id, call.message.message_id)
            except Exception:
                pass
            send_main_menu(call.message.chat.id, user_id, username, "تم تأكيد اشتراكك! القائمة الرئيسية 📋")
        else:
            bot.answer_callback_query(call.id, "لم تشترك في جميع القنوات بعد ❌", show_alert=True)
        return

    if not check_all_channels_subscribed(user_id):
        bot.answer_callback_query(call.id, "اشترك في القنوات أولاً ⚠️", show_alert=True)
        send_subscribe_prompt(call.message.chat.id)
        return

    if data == "back_main":
        user_states.pop(user_id, None)
        bot.edit_message_text(
            "القائمة الرئيسية 📋",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_main_menu_keyboard(user_id, username),
        )
        return

    if data == "cycle_lang":
        cursor.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        curr = row[0] if row and row[0] in LANG_CYCLE else "ar"
        nxt = LANG_CYCLE[(LANG_CYCLE.index(curr) + 1) % len(LANG_CYCLE)]
        cursor.execute("UPDATE users SET lang = ? WHERE user_id = ?", (nxt, user_id))
        conn.commit()
        bot.answer_callback_query(call.id, f"تم تغيير اللغة إلى {LANG_NAMES[nxt]}")
        bot.edit_message_text(
            f"تم تغيير اللغة إلى <b>{LANG_NAMES[nxt]}</b> ✅\nالقائمة الرئيسية 📋",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_main_menu_keyboard(user_id, username),
        )
        return

    if data in ("profile", "profile_refresh"):
        if data == "profile_refresh":
            bot.answer_callback_query(call.id, "تم التحديث 🔄")
        bot.edit_message_text(
            render_profile_text(user_id),
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_profile_keyboard(),
        )
        return

    if data == "earn_menu":
        user_states.pop(user_id, None)
        bot.edit_message_text(
            "اختر الطريقة التي تناسبك 🎯",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_earn_menu_keyboard(),
        )
        return

    if data == "method_1":
        bot.edit_message_text(
            render_method1_text(user_id),
            call.message.chat.id,
            call.message.message_id,
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("الرجوع 🔙", callback_data="earn_menu")
            ),
        )
        return

    if data == "method_2":
        bot.edit_message_text(
            render_method2_text(user_id),
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_method2_keyboard(),
        )
        return

    if data == "spin_wheel":
        today = current_day_key()
        cursor.execute("SELECT wheel_count, last_wheel_date FROM users WHERE user_id = ?", (user_id,))
        w_count, last_date = cursor.fetchone()
        if last_date == today:
            bot.answer_callback_query(call.id, "لقد استخدمت محاولتك اليوم، عد بعد 24 ساعة ⏳", show_alert=True)
            return
        new_count = w_count + 1
        reward = WHEEL_REWARDS.get(new_count, 5)
        cursor.execute(
            "UPDATE users SET wheel_count = ?, last_wheel_date = ? WHERE user_id = ?",
            (new_count, today, user_id),
        )
        add_points(user_id, reward)
        conn.commit()
        bot.answer_callback_query(call.id, f"مبروك! ربحت {reward} نقطة 🎰", show_alert=True)
        bot.edit_message_text(
            f"🎰 <b>نتيجة تدوير العجلة</b>\n\n"
            f"رقم المحاولة الإجمالية: <b>{new_count}</b>\n"
            f"الجائزة: <b>{reward}</b> نقطة تمت إضافتها إلى رصيدك ✅\n\n"
            + render_method2_text(user_id),
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_method2_keyboard(),
        )
        return

    if data == "method_3":
        user_states.pop(user_id, None)
        bot.edit_message_text(
            "🔗 <b>تجميع نقاط عبر اختصار الروابط</b>\n\n"
            "اختر أحد الأزرار الأربعة أدناه (كل زر متاح مرة واحدة كل 24 ساعة وتمنحك كل عملية <b>10 نقاط</b>):",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_short_links_keyboard(),
        )
        return

    if data.startswith("short_slot_link_"):
        slot_key = data.replace("short_slot_link_", "")
        today = current_day_key()
        cursor.execute(
            "SELECT code FROM link_claims WHERE user_id = ? AND slot_key = ? AND claim_date = ?",
            (user_id, slot_key, today),
        )
        existing = cursor.fetchone()
        if existing:
            bot.answer_callback_query(
                call.id,
                "لقد استخدمت هذا الزر اليوم، يمكنك استخدامه مرة أخرى بعد 24 ساعة ⏳",
                show_alert=True,
            )
            return
        cursor.execute("SELECT url FROM short_links WHERE slot_key = ?", (slot_key,))
        l_row = cursor.fetchone()
        short_url = l_row[0] if l_row else "https://example.com"
        user_states[user_id] = {"step": "waiting_site_uid", "slot_key": slot_key}
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(
            types.InlineKeyboardButton("الدخول للموقع 🌐", url=short_url),
            types.InlineKeyboardButton("الرجوع 🔙", callback_data="method_3"),
        )
        bot.edit_message_text(
            "🔗 اختصر الرابط واحصل على كود، انسخه وأرسله للبوت للحصول على <b>10 نقاط</b>.\n\n"
            "اضغط على <b>الدخول للموقع 🌐</b> في الأعلى، ثم أرسل هنا <b>آيدي حسابك في البوت</b> لتوليد الكود الخاص بك:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=kb,
        )
        return
    if data == "report_menu":
        bot.edit_message_text(
            "🛠️ إذا كنت تواجه مشكل تواصل مع المطورين:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_report_keyboard(),
        )
        return

    if data == "store_menu":
        bot.edit_message_text(
            "🛒 اختر العرض الذي يناسبك:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_store_keyboard(),
        )
        return

    if data.startswith("buy_offer_"):
        offer_key = data.replace("buy_", "")
        offer = STORE_OFFERS.get(offer_key)
        if not offer:
            return
        bot.edit_message_text(
            f"✅ لقد اخترت العرض: <b>{offer['title']}</b>\n\n"
            "أرسل للمطورين في الأسفل:\n"
            "• <b>آيدي الرابطة</b>\n"
            "• <b>السيرفر</b>\n"
            "• <b>عدد البوتات</b>\n"
            "• <b>العرض الذي تريده</b>",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_store_confirm_keyboard(),
        )
        return

    if data == "dev_panel":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "هذا القسم مخصص للمطورين فقط 🔒", show_alert=True)
            return
        user_states.pop(user_id, None)
        bot.edit_message_text(
            "🧑‍💻 <b>لوحة المطورين</b>",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_dev_panel_keyboard(),
        )
        return

    if data == "dev_add_assistant":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        cursor.execute("SELECT username FROM assistants")
        rows = [r[0] for r in cursor.fetchall()]
        list_text = "\n".join([f"• @{u}" for u in rows]) if rows else "لا يوجد مساعدون حالياً."
        user_states[user_id] = {"step": "dev_add_assistant"}
        bot.edit_message_text(
            f"➕ <b>إضافة مساعد</b>\n\n"
            f"عدد المطورين المساعدين معك في البوت: <b>{len(rows)}</b>\n"
            f"{list_text}\n\n"
            "أدخل يوزرنيم المطور الجديد (مثال: <code>new_dev</code>) لمنحه صلاحية الدخول إلى لوحة المطورين وكامل صلاحياتها:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("الرجوع 🔙", callback_data="dev_panel")
            ),
        )
        return

    if data == "dev_remove_assistant":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        cursor.execute("SELECT username FROM assistants")
        rows = [r[0] for r in cursor.fetchall()]
        list_text = "\n".join([f"• @{u}" for u in rows]) if rows else "لا يوجد مساعدون حالياً."
        user_states[user_id] = {"step": "dev_remove_assistant"}
        bot.edit_message_text(
            f"➖ <b>إزالة مساعد</b>\n\n"
            f"عدد المطورين المساعدين معك في البوت: <b>{len(rows)}</b>\n"
            f"{list_text}\n\n"
            "أدخل يوزرنيم المساعد الذي تريد إزالته من لوحة المطورين:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("الرجوع 🔙", callback_data="dev_panel")
            ),
        )
        return

    if data == "dev_search_user":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        user_states[user_id] = {"step": "dev_search_uid"}
        bot.edit_message_text(
            "🔎 <b>البحث عن مستخدم عبر آيدي</b>\n\nأرسل آيدي المستخدم (ID) الآن:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("الرجوع 🔙", callback_data="dev_panel")
            ),
        )
        return

    if data.startswith("dev_deduct_"):
        if not is_developer(user_id, username):
            return
        target_uid = int(data.replace("dev_deduct_", ""))
        user_states[user_id] = {"step": "dev_deduct_points", "target_uid": target_uid}
        bot.send_message(call.message.chat.id, f"➖ أدخل عدد النقاط التي تريد خصمها من المستخدم <code>{target_uid}</code>:")
        return

    if data.startswith("dev_add_"):
        if not is_developer(user_id, username):
            return
        target_uid = int(data.replace("dev_add_", ""))
        user_states[user_id] = {"step": "dev_add_points", "target_uid": target_uid}
        bot.send_message(call.message.chat.id, f"➕ أدخل عدد النقاط التي تريد إضافتها إلى المستخدم <code>{target_uid}</code>:")
        return

    if data == "dev_manage_links":
        if not is_developer(user_id, username):
            bot.answer_callback_query(call.id, "غير مصرح 🔒", show_alert=True)
            return
        kb = types.InlineKeyboardMarkup(row_width=1)
        for idx in range(1, 5):
            kb.add(
                types.InlineKeyboardButton(
                    f"رابط اختصار {idx} 🔗",
                    callback_data=f"dev_edit_slot_link_{idx}",
                )
            )
        kb.add(types.InlineKeyboardButton("الرجوع 🔙", callback_data="dev_panel"))
        bot.edit_message_text(
            "🔗 <b>تعطيل / تعديل الروابط</b>\n\nاختر أحد الأزرار الأربعة لعرض رابطه الحالي أو تعديله:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=kb,
        )
        return

    if data.startswith("dev_edit_slot_link_"):
        if not is_developer(user_id, username):
            return
        slot_key = data.replace("dev_edit_slot_link_", "")
        cursor.execute("SELECT url FROM short_links WHERE slot_key = ?", (slot_key,))
        row = cursor.fetchone()
        curr_url = row[0] if row else ""
        user_states[user_id] = {"step": "dev_set_link_url", "slot_key": slot_key}
        bot.edit_message_text(
            f"🔗 الرابط الحالي لزر <b>{slot_key}</b>:\n<code>{curr_url}</code>\n\n"
            "أرسل الرابط الجديد الآن ليتم استبداله مباشرة:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("الرجوع 🔙", callback_data="dev_manage_links")
            ),
        )
        return


def send_target_user_card(chat_id, target_uid):
    cursor.execute(
        "SELECT user_id, username, points, referrals_count FROM users WHERE user_id = ?",
        (target_uid,),
    )
    row = cursor.fetchone()
    if not row:
        bot.send_message(chat_id, "❌ لم يتم العثور على مستخدم بهذا الآيدي.")
        return
    uid, uname, pts, refs = row
    uname_disp = f"@{uname}" if uname else "غير متوفر"
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("خصم نقاط ➖", callback_data=f"dev_deduct_{uid}"),
        types.InlineKeyboardButton("إضافة نقاط ➕", callback_data=f"dev_add_{uid}"),
    )
    kb.add(types.InlineKeyboardButton("الرجوع 🔙", callback_data="dev_panel"))
    bot.send_message(
        chat_id,
        "✅ <b>تم العثور على المستخدم</b>\n\n"
        f"• الآيدي: <code>{uid}</code>\n"
        f"• اليوزرنيم: {uname_disp}\n"
        f"• عدد نقاطه: <b>{pts}</b>\n"
        f"• عدد الأشخاص المنضمين عبر رابط الإحالة: <b>{refs}</b>",
        reply_markup=kb,
    )


@bot.message_handler(func=lambda message: True)
def handle_messages(message):
    user_id = message.from_user.id
    username = message.from_user.username or ""
    ensure_user(user_id, username)
    text = (message.text or "").strip()
    state = user_states.get(user_id)
    if not state:
        return
    step = state.get("step")

    if step == "waiting_site_uid":
        slot_key = state.get("slot_key")
        today = current_day_key()
        try:
            entered_uid = int(text)
        except ValueError:
            bot.send_message(message.chat.id, "⚠️ أرسل آيدي رقمياً صحيحاً.")
            return
        if entered_uid != user_id:
            bot.send_message(message.chat.id, "⚠️ يجب إدخال آيدي حسابك المطابق لحسابك في البوت.")
            return
        cursor.execute(
            "SELECT code FROM link_claims WHERE user_id = ? AND slot_key = ? AND claim_date = ?",
            (user_id, slot_key, today),
        )
        if cursor.fetchone():
            user_states.pop(user_id, None)
            bot.send_message(message.chat.id, "⏳ لقد استخدمت هذا الزر اليوم بالفعل.")
            return
        code = f"CODE-{random.randint(100000, 999999)}"
        user_states[user_id] = {"step": "waiting_code_submit", "slot_key": slot_key, "generated_code": code}
        bot.send_message(
            message.chat.id,
            f"🔐 الكود الصالح لحسابك الآن:\n<code>{code}</code>\n\n"
            "انسخ هذا الكود وأرسله هنا في الدردشة للحصول على <b>10 نقاط</b>:",
        )
        return

    if step == "waiting_code_submit":
        slot_key = state.get("slot_key")
        generated_code = state.get("generated_code")
        today = current_day_key()
        if text != generated_code:
            bot.send_message(message.chat.id, "❌ الكود غير مطابق، أرسل الكود الصحيح المولد لحسابك.")
            return
        cursor.execute(
            "SELECT 1 FROM link_claims WHERE user_id = ? AND slot_key = ? AND claim_date = ?",
            (user_id, slot_key, today),
        )
        if cursor.fetchone():
            user_states.pop(user_id, None)
            bot.send_message(message.chat.id, "⏳ تم استخدام هذا الزر اليوم بالفعل.")
            return
        cursor.execute(
            "INSERT INTO link_claims (user_id, slot_key, claim_date, code) VALUES (?, ?, ?, ?)",
            (user_id, slot_key, today, generated_code),
        )
        add_points(user_id, 10)
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(
            message.chat.id,
            "🎉 تم التحقق من الكود بنجاح! تمت إضافة <b>10 نقاط</b> إلى حسابك.",
            reply_markup=build_short_links_keyboard(),
        )
        return

    if not is_developer(user_id, username):
        user_states.pop(user_id, None)
        return

    if step == "dev_add_assistant":
        target_u = normalize_username(text)
        if not target_u:
            bot.send_message(message.chat.id, "⚠️ أدخل يوزرنيم صحيحاً.")
            return
        cursor.execute("INSERT OR IGNORE INTO assistants (username) VALUES (?)", (target_u,))
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(
            message.chat.id,
            f"✅ تم منح <code>@{target_u}</code> صلاحية الدخول إلى لوحة المطورين وكامل صلاحياتها.",
            reply_markup=build_dev_panel_keyboard(),
        )
        return

    if step == "dev_remove_assistant":
        target_u = normalize_username(text)
        cursor.execute("DELETE FROM assistants WHERE LOWER(username) = ?", (target_u,))
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(
            message.chat.id,
            f"🗑️ تم إزالة <code>@{target_u}</code> من قائمة المساعدين.",
            reply_markup=build_dev_panel_keyboard(),
        )
        return

    if step == "dev_search_uid":
        try:
            target_uid = int(text)
        except ValueError:
            bot.send_message(message.chat.id, "⚠️ أرسل آيدي رقمياً صحيحاً.")
            return
        user_states.pop(user_id, None)
        send_target_user_card(message.chat.id, target_uid)
        return

    if step == "dev_deduct_points":
        target_uid = state.get("target_uid")
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError()
        except ValueError:
            bot.send_message(message.chat.id, "⚠️ أدخل رقماً موجباً صحيحاً للنقاط.")
            return
        cursor.execute("SELECT points FROM users WHERE user_id = ?", (target_uid,))
        row = cursor.fetchone()
        if not row:
            bot.send_message(message.chat.id, "❌ المستخدم غير موجود.")
            user_states.pop(user_id, None)
            return
        add_points(target_uid, -amount)
        user_states.pop(user_id, None)
        bot.send_message(message.chat.id, f"✅ تم خصم <b>{amount}</b> نقطة من المستخدم <code>{target_uid}</code>.")
        send_target_user_card(message.chat.id, target_uid)
        return

    if step == "dev_add_points":
        target_uid = state.get("target_uid")
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError()
        except ValueError:
            bot.send_message(message.chat.id, "⚠️ أدخل رقماً موجباً صحيحاً للنقاط.")
            return
        cursor.execute("SELECT points FROM users WHERE user_id = ?", (target_uid,))
        row = cursor.fetchone()
        if not row:
            bot.send_message(message.chat.id, "❌ المستخدم غير موجود.")
            user_states.pop(user_id, None)
            return
        add_points(target_uid, amount)
        user_states.pop(user_id, None)
        bot.send_message(message.chat.id, f"✅ تمت إضافة <b>{amount}</b> نقطة إلى المستخدم <code>{target_uid}</code>.")
        send_target_user_card(message.chat.id, target_uid)
        return

    if step == "dev_set_link_url":
        slot_key = state.get("slot_key")
        if not (text.startswith("http://") or text.startswith("https://")):
            bot.send_message(message.chat.id, "⚠️ يجب أن يبدأ الرابط بـ http:// أو https://")
            return
        cursor.execute(
            "INSERT OR REPLACE INTO short_links (slot_key, url) VALUES (?, ?)",
            (slot_key, text),
        )
        conn.commit()
        user_states.pop(user_id, None)
        bot.send_message(
            message.chat.id,
            f"✅ تم تحديث رابط <b>{slot_key}</b> إلى:\n<code>{text}</code>",
            reply_markup=build_dev_panel_keyboard(),
        )
        return


web_app = Flask(__name__)


@web_app.route("/")
def home():
    return "Bot is alive!"


@web_app.route("/claim")
def claim_page():
    return render_template_string(CLAIM_PAGE_HTML)


@web_app.route("/api/issue-code", methods=["POST"])
def api_issue_code():
    payload = request.get_json(silent=True) or {}
    slot_key = payload.get("slot_key", "link_1")
    try:
        uid = int(payload.get("user_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "الآيدي غير صالح"}), 400
    today = current_day_key()
    t_conn = sqlite3.connect(DB_PATH)
    t_cur = t_conn.cursor()
    try:
        t_cur.execute("SELECT user_id FROM users WHERE user_id = ?", (uid,))
        if not t_cur.fetchone():
            return jsonify({"error": "هذا الآيدي غير مسجل في البوت، اضغط /start في البوت أولاً"}), 404
        t_cur.execute(
            "SELECT code FROM link_claims WHERE user_id = ? AND slot_key = ? AND claim_date = ?",
            (uid, slot_key, today),
        )
        existing = t_cur.fetchone()
        if existing:
            return jsonify({"error": "لقد استخدمت هذا الزر اليوم، عد بعد 24 ساعة"}), 429
        code = f"CODE-{random.randint(100000, 999999)}"
        user_states[uid] = {"step": "waiting_code_submit", "slot_key": slot_key, "generated_code": code}
        return jsonify({"code": code})
    finally:
        t_conn.close()


def run_web():
    port = int(os.environ.get("PORT", 10000))
    web_app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    print("Bot is running...")
    bot.infinity_polling(skip_pending=True)
