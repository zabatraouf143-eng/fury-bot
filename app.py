import os
import time
import uuid
import sqlite3
import threading
from flask import Flask, request, jsonify, render_template
from flask_socketio import SocketIO, emit, join_room
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

from database import DB_PATH, init_db, hash_pw, generate_uid, get_user_dict
import match_engine as me

# ==========================================
# الإعدادات الأساسية والتوكن
# ==========================================
BOT_TOKEN = "8925665338:AAE2rAkAOcsuztiF44wWJtHjROW6uLirk0c"
WEBAPP_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://fury-bot-1.onrender.com")
DEV_USERNAME = "raouf100k"

app = Flask(__name__)
app.config["SECRET_KEY"] = "haunted_cats_online_secret_2026"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")
bot = telebot.TeleBot(BOT_TOKEN)


def ensure_schema_columns():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("PRAGMA table_info(users)")
    existing_cols = {row[1] for row in c.fetchall()}
    migrations = {
        "banner": "TEXT DEFAULT 'default_banner'",
        "avatar": "TEXT DEFAULT 'default_avatar'",
        "owned_banners": "TEXT DEFAULT 'default_banner'",
        "owned_avatars": "TEXT DEFAULT 'default_avatar'",
    }
    for col, col_def in migrations.items():
        if col not in existing_cols:
            c.execute(f"ALTER TABLE users ADD COLUMN {col} {col_def}")
    conn.commit()
    conn.close()


ensure_schema_columns()
me.init_engine(socketio, DB_PATH, get_user_dict)

dev_states = {}
pending_squad_invites = {}  # (leader_uid, target_uid) -> {"from_name": ..., "ts": ...}


def is_developer(message) -> bool:
    username = (getattr(message.from_user, "username", None) or "").strip().lower()
    return username == DEV_USERNAME


def find_user_uid_by_input(raw_uid: str):
    cleaned = (raw_uid or "").strip()
    if not cleaned:
        return None
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT game_uid FROM users WHERE game_uid=?", (cleaned,))
    row = c.fetchone()
    if not row and cleaned.isdigit():
        c.execute("SELECT game_uid FROM users WHERE CAST(game_uid AS INTEGER)=?", (int(cleaned),))
        row = c.fetchone()
    conn.close()
    return row[0] if row else None


# ==========================================
# مسارات API (الحسابات، الأصدقاء، الخزنة، المتجر)
# ==========================================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/register", methods=["POST"])
def register():
    data = request.json or {}
    email = (data.get("email") or "").lower().strip()
    pw = data.get("password") or ""
    if not email or not pw:
        return jsonify({"ok": False, "error": "يرجى إدخال الجيميل وكلمة المرور."})

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE email=?", (email,))
    if c.fetchone():
        conn.close()
        return jsonify({"ok": False, "error": "هذا الجيميل مسجل مسبقاً! اختر استرداد حساب."})

    uid = generate_uid()
    c.execute(
        """INSERT INTO users
           (game_uid, email, password_hash, nickname, gems, banner, avatar, owned_banners, owned_avatars)
           VALUES (?, ?, ?, ?, 0, 'default_banner', 'default_avatar', 'default_banner', 'default_avatar')""",
        (uid, email, hash_pw(pw), f"Cat_{uid[:4]}"),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.json or {}
    email = (data.get("email") or "").lower().strip()
    pw = data.get("password") or ""

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT game_uid FROM users WHERE email=? AND password_hash=?",
        (email, hash_pw(pw)),
    )
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "عذراً لا يوجد هذا الحساب في اللعبة أو كلمة المرور خاطئة."})

    user = get_user_dict(conn, row[0])
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/set_nickname", methods=["POST"])
def set_nickname():
    data = request.json or {}
    nickname = (data.get("nickname") or "").strip()
    uid = (data.get("uid") or "").strip()
    if not nickname or not uid:
        return jsonify({"ok": False, "error": "اسم غير صالح."})

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET nickname=? WHERE game_uid=?", (nickname, uid))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/user/<uid>")
def refresh_user(uid):
    real_uid = find_user_uid_by_input(uid) or uid
    conn = sqlite3.connect(DB_PATH)
    user = get_user_dict(conn, real_uid)
    conn.close()
    if not user:
        return jsonify({"ok": False, "error": "الحساب غير موجود"})
    return jsonify({"ok": True, "user": user})


@app.route("/api/friend/request", methods=["POST"])
def friend_request():
    data = request.json or {}
    s_uid = (data.get("sender_uid") or "").strip()
    r_uid = find_user_uid_by_input(data.get("receiver_uid") or "")
    if not s_uid or not r_uid:
        return jsonify({"ok": False, "message": "لا يوجد مستخدم بهذا الآيدي في اللعبة."})
    if s_uid == r_uid:
        return jsonify({"ok": False, "message": "لا يمكنك إضافة نفسك!"})

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT id, status FROM friends WHERE (sender_uid=? AND receiver_uid=?) OR (sender_uid=? AND receiver_uid=?)",
        (s_uid, r_uid, r_uid, s_uid),
    )
    existing = c.fetchone()
    if existing:
        conn.close()
        msg = "أنتما أصدقاء بالفعل!" if existing[1] == "accepted" else "طلب الصداقة مرسل مسبقاً."
        return jsonify({"ok": False, "message": msg})

    c.execute(
        "INSERT INTO friends (sender_uid, receiver_uid, status) VALUES (?, ?, 'pending')",
        (s_uid, r_uid),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "message": "تم إرسال طلب الصداقة بنجاح!"})


@app.route("/api/friend/requests/<uid>")
def get_requests(uid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """SELECT f.sender_uid, u.nickname FROM friends f
           JOIN users u ON f.sender_uid = u.game_uid
           WHERE f.receiver_uid=? AND f.status='pending'""",
        (uid,),
    )
    reqs = [{"sender_uid": r[0], "nickname": r[1]} for r in c.fetchall()]
    conn.close()
    return jsonify({"requests": reqs})


@app.route("/api/friend/accept", methods=["POST"])
def accept_friend():
    data = request.json or {}
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE friends SET status='accepted' WHERE sender_uid=? AND receiver_uid=?",
        (data.get("sender_uid"), data.get("receiver_uid")),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/friends/<uid>")
def list_friends(uid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """SELECT u.game_uid, u.nickname, u.is_online FROM users u
           JOIN friends f ON (u.game_uid = f.sender_uid OR u.game_uid = f.receiver_uid)
           WHERE (f.sender_uid=? OR f.receiver_uid=?) AND f.status='accepted' AND u.game_uid != ?""",
        (uid, uid, uid),
    )
    friends = [
        {
            "game_uid": r[0],
            "nickname": r[1],
            "is_online": bool(r[2] or r[0] in me.uid_to_sid),
        }
        for r in c.fetchall()
    ]
    conn.close()
    return jsonify({"friends": friends})
@app.route("/api/vault/equip_skin", methods=["POST"])
def equip_skin():
    data = request.json or {}
    uid = data.get("uid")
    skin = data.get("skin")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owned_skins FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})
    owned = [x for x in (row[0] or "").split(",") if x]
    if skin not in owned:
        conn.close()
        return jsonify({"ok": False, "error": "هذه اللبسة غير موجودة في خزنتك."})
    c.execute("UPDATE users SET skin=? WHERE game_uid=?", (skin, uid))
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/vault/equip_banner", methods=["POST"])
def equip_banner():
    data = request.json or {}
    uid = data.get("uid")
    banner = data.get("banner")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owned_banners FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})
    owned = [x for x in (row[0] or "").split(",") if x]
    if banner not in owned:
        conn.close()
        return jsonify({"ok": False, "error": "هذا البنر غير موجود في خزنتك."})
    c.execute("UPDATE users SET banner=? WHERE game_uid=?", (banner, uid))
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/vault/equip_avatar", methods=["POST"])
def equip_avatar():
    data = request.json or {}
    uid = data.get("uid")
    avatar = data.get("avatar")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owned_avatars FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})
    owned = [x for x in (row[0] or "").split(",") if x]
    if avatar not in owned:
        conn.close()
        return jsonify({"ok": False, "error": "هذا الأفتار غير موجود في خزنتك."})
    c.execute("UPDATE users SET avatar=? WHERE game_uid=?", (avatar, uid))
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/skin", methods=["POST"])
def shop_skin():
    data = request.json or {}
    uid = data.get("uid")
    skin = data.get("skin")
    cost = int(data.get("cost", 0))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_skins FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})

    gems, owned = row
    owned_list = [x for x in (owned or "").split(",") if x]
    if skin not in owned_list:
        if gems < cost:
            conn.close()
            return jsonify({"ok": False, "error": "لا تملك جواهر كافية!"})
        gems -= cost
        owned_list.append(skin)

    c.execute(
        "UPDATE users SET gems=?, skin=?, owned_skins=? WHERE game_uid=?",
        (gems, skin, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/emote", methods=["POST"])
def shop_emote():
    data = request.json or {}
    uid = data.get("uid")
    emote = data.get("emote")
    cost = int(data.get("cost", 150))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_emotes FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})

    gems, owned = row
    owned_list = [x for x in (owned or "").split(",") if x]
    if emote not in owned_list:
        if gems < cost:
            conn.close()
            return jsonify({"ok": False, "error": "لا تملك جواهر كافية!"})
        gems -= cost
        owned_list.append(emote)

    c.execute(
        "UPDATE users SET gems=?, owned_emotes=? WHERE game_uid=?",
        (gems, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/banner", methods=["POST"])
def shop_banner():
    data = request.json or {}
    uid = data.get("uid")
    banner = data.get("banner")
    cost = int(data.get("cost", 150))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_banners FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})

    gems, owned = row
    owned_list = [x for x in (owned or "").split(",") if x]
    if banner not in owned_list:
        if gems < cost:
            conn.close()
            return jsonify({"ok": False, "error": "لا تملك جواهر كافية!"})
        gems -= cost
        owned_list.append(banner)

    c.execute(
        "UPDATE users SET gems=?, banner=?, owned_banners=? WHERE game_uid=?",
        (gems, banner, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/avatar", methods=["POST"])
def shop_avatar():
    data = request.json or {}
    uid = data.get("uid")
    avatar = data.get("avatar")
    cost = int(data.get("cost", 120))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_avatars FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})

    gems, owned = row
    owned_list = [x for x in (owned or "").split(",") if x]
    if avatar not in owned_list:
        if gems < cost:
            conn.close()
            return jsonify({"ok": False, "error": "لا تملك جواهر كافية!"})
        gems -= cost
        owned_list.append(avatar)

    c.execute(
        "UPDATE users SET gems=?, avatar=?, owned_avatars=? WHERE game_uid=?",
        (gems, avatar, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


# ==========================================
# أحداث Socket.IO للعب الأونلاين والسكواد
# ==========================================
def try_start_matches_for_mode(mode: str):
    if mode not in me.queues:
        return
    # تنظيف الطابور من التكرارات
    seen = []
    for u in me.queues[mode]:
        if u and u not in seen:
            seen.append(u)
    me.queues[mode] = seen

    # إذا اجتمع لاعبان أو أكثر في نفس الوضع، نبدأ المباراة فوراً
    while len(me.queues[mode]) >= 2:
        match_players = me.queues[mode][:2]
        me.queues[mode] = me.queues[mode][2:]
        match_id = str(uuid.uuid4())[:8]
        me.active_matches[match_id] = me.MatchRoom(match_id, mode, match_players)

        for p_uid in match_players:
            sid = me.uid_to_sid.get(p_uid)
            if sid:
                join_room(match_id, sid=sid)
                emit("match_found", {"match_id": match_id, "mode": mode}, room=sid)


def queue_matcher_worker():
    while True:
        time.sleep(0.6)
        for mode in list(me.queues.keys()):
            if len(me.queues[mode]) >= 2:
                try_start_matches_for_mode(mode)


threading.Thread(target=queue_matcher_worker, daemon=True).start()


@socketio.on("user_online")
def on_user_online(data):
    uid = data.get("uid")
    if not uid:
        return
    me.online_sid_to_uid[request.sid] = uid
    me.uid_to_sid[uid] = request.sid
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET is_online=1 WHERE game_uid=?", (uid,))
    conn.commit()
    conn.close()


@socketio.on("disconnect")
def on_disconnect():
    uid = me.online_sid_to_uid.pop(request.sid, None)
    if uid and me.uid_to_sid.get(uid) == request.sid:
        me.uid_to_sid.pop(uid, None)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("UPDATE users SET is_online=0 WHERE game_uid=?", (uid,))
        conn.commit()
        conn.close()


@socketio.on("squad_invite")
def on_squad_invite(data):
    to_uid = data.get("to_uid")
    from_uid = data.get("from_uid")
    from_name = data.get("from_name") or "صديقك"
    if not to_uid or not from_uid:
        return
    pending_squad_invites[(from_uid, to_uid)] = {"from_name": from_name, "ts": time.time()}
    to_sid = me.uid_to_sid.get(to_uid)
    if to_sid:
        emit(
            "receive_squad_invite",
            {"from_uid": from_uid, "from_name": from_name, "to_uid": to_uid},
            room=to_sid,
        )


@socketio.on("squad_response")
def on_squad_response(data):
    leader_uid = data.get("leader_uid")
    member_uid = data.get("member_uid")
    accepted = bool(data.get("accepted"))
    if not leader_uid or not member_uid:
        return

    pending_squad_invites.pop((leader_uid, member_uid), None)
    leader_sid = me.uid_to_sid.get(leader_uid)
    member_sid = me.uid_to_sid.get(member_uid)

    if not accepted:
        if leader_sid:
            emit("squad_invite_declined", {"member_uid": member_uid}, room=leader_sid)
        return

    me.squads.setdefault(leader_uid, [leader_uid])
    if leader_uid not in me.squads[leader_uid]:
        me.squads[leader_uid].insert(0, leader_uid)
    if member_uid not in me.squads[leader_uid]:
        me.squads[leader_uid].append(member_uid)

    for m_uid in me.squads[leader_uid]:
        sid = me.uid_to_sid.get(m_uid)
        if sid:
            emit("squad_updated", {"leader_uid": leader_uid, "members": me.squads[leader_uid]}, room=sid)


@socketio.on("join_queue")
def on_join_queue(data):
    uid = data.get("uid")
    mode = data.get("mode", "30p")
    if not uid:
        return
    if mode not in me.queues:
        mode = "30p"

    me.uid_to_sid[uid] = request.sid
    me.online_sid_to_uid[request.sid] = uid

    group = me.squads.get(uid, [uid])
    for member in group:
        for q_mode in me.queues:
            if member in me.queues[q_mode]:
                me.queues[q_mode].remove(member)
        me.queues[mode].append(member)

    try_start_matches_for_mode(mode)


@socketio.on("enter_match_room")
def on_enter_match_room(data):
    match_id = data.get("match_id")
    uid = data.get("uid")
    if match_id and match_id in me.active_matches:
        join_room(match_id)
        if uid:
            me.uid_to_sid[uid] = request.sid
            me.online_sid_to_uid[request.sid] = uid


@socketio.on("leave_queue")
def on_leave_queue(data):
    uid = data.get("uid")
    mode = data.get("mode", "30p")
    if uid in me.queues[mode]:
        me.queues[mode].remove(uid)


@socketio.on("player_action")
def on_player_action(data):
    m = me.active_matches.get(data.get("match_id"))
    if not m:
        return
    uid = data.get("uid")
    p = m.players.get(uid)
    if not p or not p["alive"]:
        return
    act = data.get("action")

    if act == "claim_room":
        for rid, r in m.dorm_rooms.items():
            if r["owner_uid"] is None:
                r["owner_uid"] = uid
                p["room_id"] = rid
                p["sleeping"] = True
                p["x"] = 100 + (rid % 6) * 120
                p["y"] = 90 if rid < (m.rooms_count // 2) else 430
                break
    elif act == "upgrade_bed" and p["room_id"] is not None:
        r = m.dorm_rooms[p["room_id"]]
        cost = 25 * (2 ** (r["bed_lvl"] - 1))
        if p["gold"] >= cost:
            p["gold"] -= cost
            r["bed_lvl"] += 1
    elif act == "upgrade_door" and p["room_id"] is not None:
        r = m.dorm_rooms[p["room_id"]]
        cost = 30 * (2 ** (r["door_lvl"] - 1))
        if p["gold"] >= cost:
            p["gold"] -= cost
            r["door_lvl"] += 1
            r["door_max_hp"] *= 2
            r["door_hp"] = r["door_max_hp"]
    elif act == "build_turret" and p["room_id"] is not None:
        r = m.dorm_rooms[p["room_id"]]
        if p["gold"] >= 40 and len(r["turrets"]) < 6:
            p["gold"] -= 40
            r["turrets"].append(1)


# ==========================================
# بوت تيليغرام ولوحة المطورين لـ @raouf100K
# ==========================================
@bot.message_handler(commands=["start"])
def send_welcome(message):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🎮 العب أونلاين الآن (داخل تيليغرام)", web_app=WebAppInfo(url=WEBAPP_URL)))
    markup.add(InlineKeyboardButton("🌐 فتح في متصفح كروم", url=WEBAPP_URL))
    if is_developer(message):
        markup.add(InlineKeyboardButton("🛠️ لوحة المطورين", callback_data="dev_panel"))

    bot.send_message(
        message.chat.id,
        "🐱 أهلاً بك في **Haunted Cats Online**!\n"
        "اللعبة أونلاين بالكامل بالعرض: أنشئ حسابك، اجمع أصدقاءك في سكواد، واهرب إلى الغرف قبل وصول صياد الأحلام!",
        parse_mode="Markdown",
        reply_markup=markup,
    )


@bot.callback_query_handler(func=lambda call: call.data == "dev_panel")
def handle_dev_panel_button(call):
    if not is_developer(call):
        bot.answer_callback_query(call.id, "هذا الزر مخصص للمطور فقط.", show_alert=True)
        return
    dev_states[call.from_user.id] = {"step": "waiting_uid"}
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "🆔 أدخل **آيدي الحساب (ID)** في اللعبة الذي تريد إرسال الجواهر إليه:", parse_mode="Markdown")


@bot.message_handler(func=lambda m: m.from_user and m.from_user.id in dev_states)
def process_dev_steps(message):
    tg_id = message.from_user.id
    if not is_developer(message):
        dev_states.pop(tg_id, None)
        return

    state = dev_states[tg_id]
    text = (message.text or "").strip()

    if state["step"] == "waiting_uid":
        real_uid = find_user_uid_by_input(text)
        if not real_uid:
            bot.send_message(message.chat.id, "❌ لا يوجد حساب بهذا الـ ID في اللعبة. أرسل ID صحيحاً:")
            return
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT game_uid, nickname, gems FROM users WHERE game_uid=?", (real_uid,))
        row = c.fetchone()
        conn.close()
        state["target_uid"] = row[0]
        state["target_name"] = row[1]
        state["step"] = "waiting_gems"
        bot.send_message(
            message.chat.id,
            f"✅ تم تحديد اللاعب: **{row[1]}** (`{row[0]}`) — الرصيد الحالي: `{row[2]}` 💎\n"
            "💎 أدخل **عدد الجواهر** التي تريد إرسالها له الآن:",
            parse_mode="Markdown",
        )

    elif state["step"] == "waiting_gems":
        try:
            gems_to_add = int(text)
            if gems_to_add <= 0:
                raise ValueError()
        except ValueError:
            bot.send_message(message.chat.id, "⚠️ أدخل رقماً صحيحاً أكبر من صفر لعدد الجواهر:")
            return

        target_uid = state["target_uid"]
        target_name = state["target_name"]
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("UPDATE users SET gems = gems + ? WHERE game_uid=?", (gems_to_add, target_uid))
        conn.commit()
        c.execute("SELECT gems FROM users WHERE game_uid=?", (target_uid,))
        new_gems = c.fetchone()[0]
        conn.close()

        dev_states.pop(tg_id, None)
        bot.send_message(
            message.chat.id,
            f"🎉 تم إرسال **{gems_to_add}** جوهرة بنجاح إلى **{target_name}** (`{target_uid}`)!\n"
            f"💎 رصيده الجديد الآن: **{new_gems}** جوهرة.",
            parse_mode="Markdown",
        )


def run_bot():
    try:
        bot.remove_webhook()
    except Exception:
        pass
    bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)


threading.Thread(target=run_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    socketio.run(app, host="0.0.0.0", port=port, allow_unsafe_werkzeug=True)
           
