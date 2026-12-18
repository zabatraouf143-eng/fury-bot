from telebot import types
from config import PRIMARY_ADMIN
import db
from texts import t

admin_states = {}


def _is_primary(username: str | None) -> bool:
    return (username or "").lstrip("@").lower() == PRIMARY_ADMIN


def _admin_menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(types.KeyboardButton("📢 تعديل قنوات"), types.KeyboardButton("➕ إضافة مساعد"))
    kb.row(types.KeyboardButton("➖ طرد مساعد"), types.KeyboardButton("➕ إضافة نقاط عبر ID"))
    kb.row(types.KeyboardButton("➖ خصم نقاط"), types.KeyboardButton("📣 إضافة منشور"))
    kb.row(types.KeyboardButton("🎁 نقاط للجميع"), types.KeyboardButton("🚫 حظر وفك حظر"))
    kb.row(types.KeyboardButton("🔙 رجوع"))
    return kb


def register_admin_handlers(bot):
    @bot.message_handler(func=lambda m: (m.text or "").strip() == t("ar", "btn_admin") or (m.text or "").strip() == "👑 لوحة الأدمن")
    def open_admin(message):
        uname = (message.from_user.username or "").lower()
        if not _is_primary(uname) and not db.is_admin(uname):
            bot.send_message(message.chat.id, "⛔ هذه اللوحة مخصصة للمطور فقط.")
            return
        bot.send_message(message.chat.id, "👑 مرحباً بك في لوحة الأدمن:", reply_markup=_admin_menu())

    @bot.message_handler(func=lambda m: message_in_admin_flow(m) if False else (m.from_user.id in admin_states))
    def admin_flow(message):
        uid = message.from_user.id
        uname = (message.from_user.username or "").lower()
        if not db.is_admin(uname):
            admin_states.pop(uid, None)
            return

        state = admin_states[uid]
        step = state["step"]
        text = (message.text or "").strip()

        if step == "ch_url":
            state["url"] = text
            state["step"] = "ch_action"
            kb = types.InlineKeyboardMarkup()
            kb.add(
                types.InlineKeyboardButton("➕ إضافة", callback_data="adm_ch_add"),
                types.InlineKeyboardButton("➖ إزالة", callback_data="adm_ch_rem"),
            )
            bot.send_message(message.chat.id, f"اختر الإجراء للقناة:\n{text}", reply_markup=kb)
            return

        if step == "add_mod":
            db.add_admin(text, uname)
            admin_states.pop(uid, None)
            bot.send_message(message.chat.id, f"✅ تم إضافة @{text.lstrip('@')} كمشرف على البوت.")
            return

        if step == "rem_mod":
            ok = db.remove_admin(text)
            admin_states.pop(uid, None)
            msg = "✅ تم طرد المساعد." if ok else "❌ لا يمكن طرد المطور الأساسي أو غير موجود."
            bot.send_message(message.chat.id, msg)
            return

        if step == "pts_add_id":
            if not text.isdigit():
                bot.send_message(message.chat.id, "❌ أرسل آيدي رقمي صحيح.")
                return
            state["target_id"] = int(text)
            state["step"] = "pts_add_val"
            bot.send_message(message.chat.id, "أدخل عدد النقاط التي تريد إضافتها:")
            return

        if step == "pts_add_val":
            try:
                val = int(text)
            except ValueError:
                bot.send_message(message.chat.id, "❌ أدخل رقماً صحيحاً.")
                return
            db.add_points(state["target_id"], val, f"admin_add:{uname}")
            admin_states.pop(uid, None)
            bot.send_message(message.chat.id, f"✅ تم إضافة {val} نقطة للمستخدم {state['target_id']}.")
            return

        if step == "pts_sub_id":
            if not text.isdigit():
                bot.send_message(message.chat.id, "❌ أرسل آيدي رقمي صحيح.")
                return
            state["target_id"] = int(text)
            state["step"] = "pts_sub_val"
            bot.send_message(message.chat.id, "أدخل عدد النقاط التي تريد خصمها:")
            return

        if step == "pts_sub_val":
            try:
                val = abs(int(text))
            except ValueError:
                bot.send_message(message.chat.id, "❌ أدخل رقماً صحيحاً.")
                return
            db.add_points(state["target_id"], -val, f"admin_sub:{uname}")
            admin_states.pop(uid, None)
            bot.send_message(message.chat.id, f"✅ تم خصم {val} نقطة من المستخدم {state['target_id']}.")
            return

        if step == "broadcast_msg":
            state["msg"] = message
            state["step"] = "broadcast_confirm"
            kb = types.InlineKeyboardMarkup()
            kb.add(
                types.InlineKeyboardButton("✅ تأكيد النشر", callback_data="bc_ok"),
                types.InlineKeyboardButton("❌ إلغاء", callback_data="bc_no"),
            )
            bot.send_message(message.chat.id, "📩 تم استلام منشورك، هل تريد نشره للجميع؟", reply_markup=kb)
            return

        if step == "mass_pts_val":
            try:
                state["pts"] = int(text)
            except ValueError:
                bot.send_message(message.chat.id, "❌ أدخل رقماً صحيحاً.")
                return
            state["step"] = "mass_pts_msg"
            bot.send_message(message.chat.id, "أدخل الرسالة التي تريد إرسالها مع النقاط:")
            return

        if step == "mass_pts_msg":
            state["text"] = text
            state["step"] = "mass_pts_confirm"
            kb = types.InlineKeyboardMarkup()
            kb.add(
                types.InlineKeyboardButton("✅ تأكيد", callback_data="mp_ok"),
                types.InlineKeyboardButton("❌ إلغاء", callback_data="mp_no"),
            )
            bot.send_message(
                message.chat.id,
                f"تم استلام الرسالة وعدد النقاط ({state['pts']}). كيف تريد أن تكمل؟",
                reply_markup=kb,
            )
            return

        if step == "ban_lookup":
            if not text.isdigit():
                bot.send_message(message.chat.id, "❌ أرسل آيدي رقمي صحيح.")
                return
            target = int(text)
            u = db.get_user(target)
            if not u:
                bot.send_message(message.chat.id, "❌ لم يتم العثور على المستخدم.")
                return
            info = db.get_ban_info(target)
            state["target_id"] = target
            state["step"] = "ban_choice"
            status = "محظور" if info["active"] else "غير محظور"
            rem = str(info["remaining"]).split(".")[0] if info["remaining"] else "—"
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("🚫 حظر", callback_data="ban_type_menu"))
            kb.add(types.InlineKeyboardButton("🔓 فك الحظر", callback_data="unban_ask"))
            kb.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="ban_cancel"))
            bot.send_message(
                message.chat.id,
                f"👤 تم العثور على المستخدم <code>{target}</code>\n"
                f"📌 الحالة: {status}\n"
                f"⏳ النوع الحالي: {info['ban_type']}\n"
                f"⌛ المتبقي: {rem}\n"
                f"🔢 عدد مرات الحظر: {info['ban_count']}\n"
                f"كيف تريد أن تكمل؟",
                reply_markup=kb,
              )
    @bot.message_handler(
        func=lambda m: (m.text or "").strip()
        in {
            "📢 تعديل قنوات",
            "➕ إضافة مساعد",
            "➖ طرد مساعد",
            "➕ إضافة نقاط عبر ID",
            "➖ خصم نقاط",
            "📣 إضافة منشور",
            "🎁 نقاط للجميع",
            "🚫 حظر وفك حظر",
        }
    )
    def admin_menu_actions(message):
        uid = message.from_user.id
        uname = (message.from_user.username or "").lower()
        if not db.is_admin(uname):
            bot.send_message(message.chat.id, "⛔ غير مسموح لك بالدخول.")
            return
        text = (message.text or "").strip()
        if text == "📢 تعديل قنوات":
            admin_states[uid] = {"step": "ch_url"}
            bot.send_message(message.chat.id, "أدخل رابط القناة:")
        elif text == "➕ إضافة مساعد":
            admin_states[uid] = {"step": "add_mod"}
            bot.send_message(message.chat.id, "أدخل اسم المستخدم المساعد الجديد:")
        elif text == "➖ طرد مساعد":
            admin_states[uid] = {"step": "rem_mod"}
            bot.send_message(message.chat.id, "أدخل اسم المستخدم للمساعد المراد طرده:")
        elif text == "➕ إضافة نقاط عبر ID":
            admin_states[uid] = {"step": "pts_add_id"}
            bot.send_message(message.chat.id, "أدخل آيدي المستخدم:")
        elif text == "➖ خصم نقاط":
            admin_states[uid] = {"step": "pts_sub_id"}
            bot.send_message(message.chat.id, "أدخل آيدي المستخدم:")
        elif text == "📣 إضافة منشور":
            admin_states[uid] = {"step": "broadcast_msg"}
            bot.send_message(message.chat.id, "أدخل منشورك هنا (صورة، فيديو، رابط، ملف، صوت، أو نص):")
        elif text == "🎁 نقاط للجميع":
            admin_states[uid] = {"step": "mass_pts_val"}
            bot.send_message(message.chat.id, "أدخل عدد النقاط:")
        elif text == "🚫 حظر وفك حظر":
            admin_states[uid] = {"step": "ban_lookup"}
            bot.send_message(message.chat.id, "أدخل آيدي الحساب:")

    @bot.callback_query_handler(func=lambda c: c.data.startswith(("adm_ch_", "bc_", "mp_", "ban_", "unban_")))
    def admin_callbacks(call):
        uid = call.from_user.id
        uname = (call.from_user.username or "").lower()
        if not db.is_admin(uname):
            bot.answer_callback_query(call.id, "⛔ غير مسموح.", show_alert=True)
            return

        state = admin_states.get(uid)
        data = call.data

        if data in ("adm_ch_add", "adm_ch_rem") and state and "url" in state:
            url = state["url"]
            if data == "adm_ch_add":
                ok = db.add_task_channel(url)
                msg = "✅ تم إضافة القناة إلى الطريقة رقم 4." if ok else "ℹ️ القناة موجودة بالفعل."
            else:
                ok = db.remove_task_channel(url)
                msg = "✅ تم إزالة القناة من الطريقة رقم 4." if ok else "❌ لا توجد في الزر."
            admin_states.pop(uid, None)
            bot.edit_message_text(msg, call.message.chat.id, call.message.message_id)
            return

        if data in ("bc_ok", "bc_no") and state:
            if data == "bc_no":
                admin_states.pop(uid, None)
                bot.edit_message_text("❌ تم إلغاء النشر.", call.message.chat.id, call.message.message_id)
                return
            src_msg = state["msg"]
            ids = db.get_all_user_ids()
            sent = 0
            for target_id in ids:
                try:
                    bot.copy_message(target_id, src_msg.chat.id, src_msg.message_id)
                    sent += 1
                except Exception:
                    pass
            admin_states.pop(uid, None)
            bot.edit_message_text(f"✅ تم النشر إلى {sent} مستخدم.", call.message.chat.id, call.message.message_id)
            return

        if data in ("mp_ok", "mp_no") and state:
            if data == "mp_no":
                admin_states.pop(uid, None)
                bot.edit_message_text("❌ تم إلغاء العملية.", call.message.chat.id, call.message.message_id)
                return
            pts = state["pts"]
            body = state["text"]
            ids = db.get_all_user_ids()
            sent = 0
            for target_id in ids:
                try:
                    db.add_points(target_id, pts, f"mass_gift:{uname}")
                    bot.send_message(target_id, f"{body}\n\n🎁 تم إضافة {pts} نقطة إلى حسابك.")
                    sent += 1
                except Exception:
                    pass
            admin_states.pop(uid, None)
            bot.edit_message_text(f"✅ تم إرسال الرسالة والنقاط إلى {sent} مستخدم.", call.message.chat.id, call.message.message_id)
            return

        if data == "ban_cancel":
            admin_states.pop(uid, None)
            bot.edit_message_text("🔙 تم الرجوع.", call.message.chat.id, call.message.message_id)
            return

        if data == "ban_type_menu" and state and "target_id" in state:
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("⏳ حظر لمدة أسبوع", callback_data="ban_prep_week"))
            kb.add(types.InlineKeyboardButton("📅 حظر لمدة شهر", callback_data="ban_prep_month"))
            kb.add(types.InlineKeyboardButton("⛔ حظر بشكل دائم", callback_data="ban_prep_perm"))
            kb.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="ban_cancel"))
            bot.edit_message_text("اختر نوع الحظر:", call.message.chat.id, call.message.message_id, reply_markup=kb)
            return

        if data.startswith("ban_prep_") and state and "target_id" in state:
            btype = data.replace("ban_prep_", "")
            state["pending_ban"] = btype
            kb = types.InlineKeyboardMarkup()
            kb.add(
                types.InlineKeyboardButton("✅ تأكيد", callback_data="ban_do"),
                types.InlineKeyboardButton("❌ إلغاء", callback_data="ban_cancel"),
            )
            bot.edit_message_text(f"هل تريد تأكيد الحظر ({btype})؟", call.message.chat.id, call.message.message_id, reply_markup=kb)
            return

        if data == "ban_do" and state and "target_id" in state:
            target = state["target_id"]
            btype = state.get("pending_ban", "perm")
            db.set_ban(target, btype)
            admin_states.pop(uid, None)
            kind = "بشكل دائم" if btype == "perm" else "بشكل مؤقت"
            bot.edit_message_text(f"✅ تم حظر المستخدم {target} {kind}.", call.message.chat.id, call.message.message_id)
            return

        if data == "unban_ask" and state and "target_id" in state:
            kb = types.InlineKeyboardMarkup()
            kb.add(
                types.InlineKeyboardButton("✅ تأكيد", callback_data="unban_do"),
                types.InlineKeyboardButton("❌ إلغاء", callback_data="ban_cancel"),
            )
            bot.edit_message_text("هل تريد تأكيد فك الحظر؟", call.message.chat.id, call.message.message_id, reply_markup=kb)
            return

        if data == "unban_do" and state and "target_id" in state:
            target = state["target_id"]
            db.unban_user(target)
            admin_states.pop(uid, None)
            bot.edit_message_text("✅ تم فك الحظر.", call.message.chat.id, call.message.message_id)
            try:
                bot.send_message(target, "✅ تم فك حظر حسابك يمكنك استخدامه.")
            except Exception:
                pass
          
