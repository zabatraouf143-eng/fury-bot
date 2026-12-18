import random
from datetime import datetime, timedelta, timezone
from telebot import types
from config import (
    BOT_VERSION,
    FORCE_CHANNELS,
    LANG_CYCLE,
    NOTIFY_CHANNEL,
    PRIMARY_ADMIN,
    SHOP_ADMINS,
    SHOP_OFFERS,
)
import db
from texts import t

pending_orders = {}
pending_codes = {}


def _fmt_td(td):
    if not td:
        return "0s"
    secs = int(td.total_seconds())
    h = secs // 3600
    m = (secs % 3600) // 60
    return f"{h}h {m}m"


def _check_ban(bot, user_id: int, chat_id: int, lang: str) -> bool:
    info = db.get_ban_info(user_id)
    if not info["active"]:
        return False
    btype = "دائم" if info["ban_type"] == "perm" else f"مؤقت ({_fmt_td(info['remaining'])})"
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("@raouf100K", url="https://t.me/raouf100K"))
    bot.send_message(
        chat_id,
        t(lang, "banned_msg").format(reason=info["reason"], btype=btype, uid=user_id),
        reply_markup=kb,
    )
    return True


def _is_joined_all(bot, user_id: int) -> bool:
    for _, _, ch in FORCE_CHANNELS:
        try:
            member = bot.get_chat_member(ch, user_id)
            if member.status in ("left", "kicked"):
                return False
        except Exception:
            return False
    return True


def _send_join_gate(bot, chat_id: int, lang: str):
    kb = types.InlineKeyboardMarkup()
    for i, (label, url, _) in enumerate(FORCE_CHANNELS, start=1):
        kb.add(types.InlineKeyboardButton(t(lang, "ch_btn").format(i=i) if i > 4 else f"📢 {label}", url=url))
    kb.add(types.InlineKeyboardButton(t(lang, "verify_btn"), callback_data="verify_join"))
    bot.send_message(chat_id, t(lang, "join_msg"), reply_markup=kb)


def _send_main_menu(bot, chat_id: int, user_id: int, username: str | None, lang: str):
    count = db.get_users_count()
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(types.KeyboardButton(t(lang, "btn_lang")), types.KeyboardButton(t(lang, "btn_profile")))
    kb.row(types.KeyboardButton(t(lang, "btn_earn")), types.KeyboardButton(t(lang, "btn_report")))
    kb.row(types.KeyboardButton(t(lang, "btn_shop")))
    if db.is_admin(username):
        kb.row(types.KeyboardButton(t(lang, "btn_admin")))
    bot.send_message(
        chat_id,
        t(lang, "main_menu").format(ver=BOT_VERSION, count=count),
        reply_markup=kb,
    )


def register_user_handlers(bot):
    @bot.message_handler(commands=["start"])
    def cmd_start(message):
        uid = message.from_user.id
        uname = message.from_user.username
        parts = message.text.split()
        ref_id = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None

        is_new, actual_ref = db.ensure_user(uid, uname, ref_id)
        user = db.get_user(uid)
        lang = user["lang"] if user else "ar"

        if is_new and actual_ref:
            db.add_points(actual_ref, 10, f"referral:{uid}")

        if _check_ban(bot, uid, message.chat.id, lang):
            return

        if not _is_joined_all(bot, uid):
            _send_join_gate(bot, message.chat.id, lang)
            return

        _send_main_menu(bot, message.chat.id, uid, uname, lang)

    @bot.callback_query_handler(func=lambda c: c.data == "verify_join")
    def cb_verify_join(call):
        uid = call.from_user.id
        uname = call.from_user.username
        user = db.get_user(uid)
        lang = user["lang"] if user else "ar"
        if _is_joined_all(bot, uid):
            bot.answer_callback_query(call.id)
            _send_main_menu(bot, call.message.chat.id, uid, uname, lang)
        else:
            bot.answer_callback_query(call.id, t(lang, "not_joined"), show_alert=True)
    @bot.message_handler(func=lambda m: True)
    def handle_text(message):
        uid = message.from_user.id
        uname = (message.from_user.username or "").lower()
        db.ensure_user(uid, uname)
        user = db.get_user(uid)
        lang = user["lang"] if user else "ar"
        text = (message.text or "").strip()

        if _check_ban(bot, uid, message.chat.id, lang):
            return

        if not _is_joined_all(bot, uid):
            _send_join_gate(bot, message.chat.id, lang)
            return

        # التحقق من إدخال كود الطريقة 3
        if uid in pending_codes:
            slot = pending_codes.pop(uid)
            redeemed_slot = db.redeem_method3_code(uid, text)
            if redeemed_slot == slot:
                db.add_points(uid, 10, f"method3_slot_{slot}")
                bot.send_message(message.chat.id, "✅ تم تفعيل الكود وإضافة 10 نقاط. تم قفل الزر لمدة 24 ساعة.")
            else:
                bot.send_message(message.chat.id, "❌ الكود غير صحيح أو مستعمل مسبقاً.")
            return

        # إتمام خطوات الشراء في المتجر
        if uid in pending_orders:
            order = pending_orders[uid]
            if order["step"] == "link_id":
                order["link_id"] = text
                order["step"] = "server"
                bot.send_message(message.chat.id, t(lang, "enter_server"))
                return
            if order["step"] == "server":
                order["server"] = text
                order["step"] = "confirm"
                kb = types.InlineKeyboardMarkup()
                kb.add(
                    types.InlineKeyboardButton(t(lang, "confirm_btn"), callback_data="shop_confirm"),
                    types.InlineKeyboardButton(t(lang, "cancel_btn"), callback_data="shop_cancel"),
                )
                bot.send_message(
                    message.chat.id,
                    f"📦 العرض: {order['label']}\n🆔 آيدي الرابطة: {order['link_id']}\n🌐 السيرفر: {order['server']}",
                    reply_markup=kb,
                )
                return

        if text == t(lang, "btn_lang"):
            idx = LANG_CYCLE.index(lang) if lang in LANG_CYCLE else 0
            new_lang = LANG_CYCLE[(idx + 1) % len(LANG_CYCLE)]
            db.set_user_lang(uid, new_lang)
            _send_main_menu(bot, message.chat.id, uid, uname, new_lang)
            return

        if text == t(lang, "btn_profile"):
            day_pts, week_pts, month_pts, refs = db.get_points_stats(uid)
            kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
            kb.add(types.KeyboardButton(t(new_lang := lang, "btn_back")))
            bot.send_message(
                message.chat.id,
                t(lang, "profile").format(
                    uid=uid,
                    pts=user["points"],
                    day=day_pts,
                    week=week_pts,
                    month=month_pts,
                    refs=refs,
                    uname=uname or "none",
                ),
                reply_markup=kb,
            )
            return

        if text == t(lang, "btn_earn"):
            kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
            kb.row(types.KeyboardButton(t(lang, "m1_btn")), types.KeyboardButton(t(lang, "m2_btn")))
            kb.row(types.KeyboardButton(t(lang, "m3_btn")), types.KeyboardButton(t(lang, "m4_btn")))
            kb.add(types.KeyboardButton(t(lang, "btn_back")))
            bot.send_message(message.chat.id, t(lang, "btn_earn"), reply_markup=kb)
            return

        if text == t(lang, "m1_btn"):
            bot_info = bot.get_me()
            link = f"https://t.me/{bot_info.username}?start={uid}"
            bot.send_message(message.chat.id, t(lang, "m1_text").format(link=link))
            return

        if text == t(lang, "m2_btn"):
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton(t(lang, "spin_btn"), callback_data="wheel_spin"))
            bot.send_message(message.chat.id, t(lang, "m2_text"), reply_markup=kb)
            return

        if text == t(lang, "m3_btn"):
            kb = types.InlineKeyboardMarkup()
            for s in range(1, 5):
                kb.add(types.InlineKeyboardButton(f"🔘 الزر {s}", callback_data=f"m3_slot_{s}"))
            bot.send_message(message.chat.id, t(lang, "m3_text"), reply_markup=kb)
            return

        if text == t(lang, "m4_btn"):
            channels = db.get_task_channels()
            kb = types.InlineKeyboardMarkup()
            for i, url in enumerate(channels, start=1):
                kb.add(types.InlineKeyboardButton(f"📢 قناة {i}", url=url))
            kb.add(types.InlineKeyboardButton("✅ تحقق من القنوات (+20)", callback_data="m4_claim"))
            bot.send_message(message.chat.id, t(lang, "m4_text"), reply_markup=kb)
            return

        if text == t(lang, "btn_report"):
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("@raouf100K", url="https://t.me/raouf100K"))
            kb.add(types.InlineKeyboardButton("@shad6w66", url="https://t.me/shad6w66"))
            bot.send_message(message.chat.id, t(lang, "report_text"), reply_markup=kb)
            return

        if text == t(lang, "btn_shop"):
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("🤖 4 بوتات = 50 نقطة", callback_data="buy_offer_4"))
            kb.add(types.InlineKeyboardButton("🤖 8 بوتات = 90 نقطة", callback_data="buy_offer_8"))
            kb.add(types.InlineKeyboardButton("🤖 12 بوت = 130 نقطة", callback_data="buy_offer_12"))
            bot.send_message(message.chat.id, t(lang, "shop_text"), reply_markup=kb)
            return

        if text == t(lang, "btn_back"):
            pending_orders.pop(uid, None)
            _send_main_menu(bot, message.chat.id, uid, uname, lang)

    @bot.callback_query_handler(func=lambda c: c.data == "wheel_spin")
    def cb_wheel(call):
        uid = call.from_user.id
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with db.get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT last_spin FROM wheel_spins WHERE user_id = %s", (uid,))
                row = cur.fetchone()
                if row and (now - row["last_spin"]) < timedelta(hours=24):
                    rem = timedelta(hours=24) - (now - row["last_spin"])
                    bot.answer_callback_query(call.id, f"⏳ عد بعد {_fmt_td(rem)}", show_alert=True)
                    return
                pts = random.randint(5, 15)
                cur.execute(
                    """
                    INSERT INTO wheel_spins (user_id, last_spin) VALUES (%s, %s)
                    ON CONFLICT (user_id) DO UPDATE SET last_spin = EXCLUDED.last_spin
                    """,
                    (uid, now),
                )
        db.add_points(uid, pts, "wheel")
        bot.answer_callback_query(call.id, f"🎉 ربحت {pts} نقطة!", show_alert=True)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("m3_slot_"))
    def cb_m3_slot(call):
        uid = call.from_user.id
        slot = int(call.data.split("_")[-1])
        rem = db.get_slot_lock(uid, slot)
        if rem:
            bot.answer_callback_query(call.id, f"🔒 هذا الزر مستخدم. المتبقي: {_fmt_td(rem)}", show_alert=True)
            return
        code = db.issue_method3_code(uid, slot)
        pending_codes[uid] = slot
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("🌐 الدخول للموقع", url="https://example.com"))
        bot.send_message(
            call.message.chat.id,
            f"🔐 الزر {slot}\nادخل للموقع وأدخل آيدي حسابك (<code>{uid}</code>) ثم أرسل الكود هنا للحصول على 10 نقاط.\n(كود اختباري/مرجعي: <code>{code}</code>)",
            reply_markup=kb,
        )

    @bot.callback_query_handler(func=lambda c: c.data == "m4_claim")
    def cb_m4_claim(call):
        uid = call.from_user.id
        channels = db.get_task_channels()
        added = 0
        with db.get_conn() as conn:
            with conn.cursor() as cur:
                for url in channels:
                    cur.execute(
                        "SELECT 1 FROM claimed_tasks WHERE user_id=%s AND channel_url=%s",
                        (uid, url),
                    )
                    if not cur.fetchone():
                        cur.execute(
                            "INSERT INTO claimed_tasks (user_id, channel_url) VALUES (%s, %s)",
                            (uid, url),
                        )
                        added += 1
        if added:
            db.add_points(uid, added * 20, "task_channels")
            bot.answer_callback_query(call.id, f"✅ تم إضافة {added * 20} نقطة!", show_alert=True)
        else:
            bot.answer_callback_query(call.id, "ℹ️ لا توجد قنوات جديدة غير مستلمة.", show_alert=True)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buy_"))
    def cb_buy(call):
        uid = call.from_user.id
        user = db.get_user(uid)
        lang = user["lang"] if user else "ar"
        key = call.data.replace("buy_", "")
        cost, bots_cnt = SHOP_OFFERS[key]
        if user["points"] < cost:
            bot.answer_callback_query(call.id, t(lang, "no_points"), show_alert=True)
            return
        label = f"{bots_cnt} بوتات = {cost} نقطة"
        pending_orders[uid] = {"key": key, "cost": cost, "label": label, "step": "link_id"}
        bot.send_message(call.message.chat.id, t(lang, "offer_selected").format(offer=label))

    @bot.callback_query_handler(func=lambda c: c.data in ("shop_confirm", "shop_cancel"))
    def cb_shop_step(call):
        uid = call.from_user.id
        user = db.get_user(uid)
        lang = user["lang"] if user else "ar"
        order = pending_orders.pop(uid, None)
        if not order:
            bot.answer_callback_query(call.id)
            return
        if call.data == "shop_cancel":
            bot.edit_message_text(t(lang, "order_canceled"), call.message.chat.id, call.message.message_id)
            return
        with db.get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO shop_orders (user_id, username, offer_key, cost, link_id, server_name)
                    VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
                    """,
                    (uid, user["username"], order["key"], order["cost"], order["link_id"], order["server"]),
                )
                order_id = cur.fetchone()["id"]
        db.add_points(uid, -order["cost"], f"shop_order_{order_id}")
        bot.edit_message_text(t(lang, "order_done"), call.message.chat.id, call.message.message_id)

        kb = types.InlineKeyboardMarkup()
        kb.add(
            types.InlineKeyboardButton("✅ تأكيد العملية", callback_data=f"ord_ok_{order_id}_{uid}"),
            types.InlineKeyboardButton("❌ إلغاء العملية", callback_data=f"ord_no_{order_id}_{uid}"),
        )
        bot.send_message(
            NOTIFY_CHANNEL,
            f"🛒 طلب جديد #{order_id}\n"
            f"👤 المستخدم: @{user['username'] or 'none'} (<code>{uid}</code>)\n"
            f"📦 العرض: {order['label']}\n"
            f"1️⃣ آيدي الرابطة: <code>{order['link_id']}</code>\n"
            f"2️⃣ سيرفر الرابطة: {order['server']}",
            reply_markup=kb,
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith(("ord_ok_", "ord_no_")))
    def cb_order_review(call):
        caller = (call.from_user.username or "").lower()
        if caller not in SHOP_ADMINS:
            bot.answer_callback_query(call.id, "⛔ غير مسموح لك بتأكيد أو إلغاء الطلب.", show_alert=True)
            return
        parts = call.data.split("_")
        action = parts[1]
        order_id = int(parts[2])
        buyer_id = int(parts[3])
        with db.get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT cost, status FROM shop_orders WHERE id = %s", (order_id,))
                row = cur.fetchone()
                if not row or row["status"] != "pending":
                    bot.answer_callback_query(call.id, "تمت معالجة الطلب مسبقاً.", show_alert=True)
                    return
                new_status = "approved" if action == "ok" else "rejected"
                cur.execute("UPDATE shop_orders SET status = %s WHERE id = %s", (new_status, order_id))
        if action == "ok":
            bot.send_message(buyer_id, "✅ تمت عملية الشراء بنجاح وتم إرسال البوتات إلى رابطتك بنجاح، تحقق منها ❤️")
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            bot.answer_callback_query(call.id, "تم التأكيد.")
        else:
            db.add_points(buyer_id, row["cost"], f"refund_order_{order_id}")
            bot.send_message(buyer_id, "❌ فشل عملية الشراء ولكن لا تقلق النقاط مازالت في حسابك يمكنك إعادة المحاولة مرة أخرى.")
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            bot.answer_callback_query(call.id, "تم الإلغاء وإرجاع النقاط.")
      
