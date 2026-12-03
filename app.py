import os
import time
import uuid
import random
import sqlite3
import threading
import hashlib
from flask import Flask, request, jsonify, render_template
from flask_socketio import SocketIO, emit, join_room
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

import match_engine as me

# ==========================================
# الإعدادات الأساسية والتوكن
# ==========================================
BOT_TOKEN = "8925665338:AAE2rAkAOcsuztiF44wWJtHjROW6uLirk0c"
WEBAPP_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://fury-bot-1.onrender.com")
DEV_USERNAME = "raouf100k"
DB_PATH = "game_online.db"

app = Flask(__name__)
app.config["SECRET_KEY"] = "haunted_cats_online_secret_2026"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")
bot = telebot.TeleBot(BOT_TOKEN)

dev_states = {}
queue_joined_at = {}
uid_last_seen = {}
pending_invites_by_uid = {}
match_lock = threading.Lock()


def is_developer(message) -> bool:
    username = (getattr(message.from_user, "username", None) or "").strip().lower()
    return username == DEV_USERNAME


def _get_nickname_by_uid(uid: str) -> str:
    clean_uid = str(uid or "").strip()
    if not clean_uid:
        return "لاعب"
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT nickname FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (clean_uid,),
    )
    row = c.fetchone()
    conn.close()
    return (row[0] if row and row[0] else f"Player_{clean_uid[:4]}")


def _resolve_sid_for_uid(uid: str):
    clean_uid = str(uid or "").strip()
    if not clean_uid:
        return None
    sid = me.uid_to_sid.get(clean_uid)
    if sid:
        return sid
    for s_id, u_id in list(me.online_sid_to_uid.items()):
        if str(u_id).strip() == clean_uid:
            me.uid_to_sid[clean_uid] = s_id
            return s_id
    return None


def _mark_user_online(uid: str, sid: str = None):
    clean_uid = str(uid or "").strip()
    if not clean_uid:
        return
    now_ts = time.time()
    uid_last_seen[clean_uid] = now_ts
    if sid:
        me.online_sid_to_uid[sid] = clean_uid
        me.uid_to_sid[clean_uid] = sid
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE users SET is_online=1, last_seen=? WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (now_ts, clean_uid),
    )
    conn.commit()
    conn.close()


# ==========================================
# 1. قاعدة البيانات (حسابات، صداقات، سكنات، رقصات، بنر، افتار)
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_uid TEXT UNIQUE,
        email TEXT UNIQUE,
        password_hash TEXT,
        nickname TEXT,
        level INTEGER DEFAULT 1,
        xp INTEGER DEFAULT 0,
        gems INTEGER DEFAULT 0,
        skin TEXT DEFAULT 'classic_cat',
        owned_skins TEXT DEFAULT 'classic_cat',
        owned_emotes TEXT DEFAULT 'wave,dance',
        banner TEXT DEFAULT 'night_neon',
        owned_banners TEXT DEFAULT 'night_neon',
        avatar TEXT DEFAULT 'cat_face',
        owned_avatars TEXT DEFAULT 'cat_face',
        is_online INTEGER DEFAULT 0,
        last_seen REAL DEFAULT 0
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS friends (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_uid TEXT,
        receiver_uid TEXT,
        status TEXT DEFAULT 'pending'
    )""")
    conn.commit()

    c.execute("PRAGMA table_info(users)")
    existing_cols = {row[1] for row in c.fetchall()}
    migrations = {
        "banner": "TEXT DEFAULT 'night_neon'",
        "owned_banners": "TEXT DEFAULT 'night_neon'",
        "avatar": "TEXT DEFAULT 'cat_face'",
        "owned_avatars": "TEXT DEFAULT 'cat_face'",
        "is_online": "INTEGER DEFAULT 0",
        "last_seen": "REAL DEFAULT 0",
    }
    for col_name, col_def in migrations.items():
        if col_name not in existing_cols:
            c.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")
    conn.commit()
    conn.close()


def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def generate_uid() -> str:
    return str(random.randint(10000000, 99999999))


def get_user_dict(conn: sqlite3.Connection, uid: str):
    clean_uid = str(uid or "").strip()
    c = conn.cursor()
    c.execute(
        """SELECT game_uid, email, nickname, level, gems, skin, owned_skins,
                  owned_emotes, banner, owned_banners, avatar, owned_avatars
           FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?""",
        (clean_uid,),
    )
    row = c.fetchone()
    if not row:
        return None
    fields = [
        "game_uid",
        "email",
        "nickname",
        "level",
        "gems",
        "skin",
        "owned_skins",
        "owned_emotes",
        "banner",
        "owned_banners",
        "avatar",
        "owned_avatars",
    ]
    return dict(zip(fields, row))


init_db()
me.init_engine(socketio, DB_PATH, get_user_dict)
if not hasattr(me, "queues") or not isinstance(me.queues, dict):
    me.queues = {}
for _m in ["1v1", "2v2", "4v4", "20v20", "2p", "30p"]:
    me.queues.setdefault(_m, [])
if not hasattr(me, "squads") or not isinstance(me.squads, dict):
    me.squads = {}
if not hasattr(me, "active_matches") or not isinstance(me.active_matches, dict):
    me.active_matches = {}
# ==========================================
# 2. مسارات API (الحسابات، الأصدقاء، الخزنة، المتجر)
# ==========================================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/register", methods=["POST"])
def register():
    data = request.json or {}
    email = data.get("email", "").lower().strip()
    pw = data.get("password", "")
    if not email or not pw:
        return jsonify({"ok": False, "error": "يرجى إدخال الجيميل وكلمة المرور."})

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE LOWER(TRIM(email))=?", (email,))
    if c.fetchone():
        conn.close()
        return jsonify({"ok": False, "error": "هذا الجيميل مسجل مسبقاً! اختر استرداد حساب."})

    uid = generate_uid()
    while True:
        c.execute("SELECT id FROM users WHERE game_uid=?", (uid,))
        if not c.fetchone():
            break
        uid = generate_uid()

    now_ts = time.time()
    c.execute(
        """INSERT INTO users
           (game_uid, email, password_hash, nickname, gems, banner, owned_banners, avatar, owned_avatars, is_online, last_seen)
           VALUES (?, ?, ?, ?, 0, 'night_neon', 'night_neon', 'cat_face', 'cat_face', 1, ?)""",
        (uid, email, hash_pw(pw), f"Cat_{uid[:4]}", now_ts),
    )
    conn.commit()
    uid_last_seen[uid] = now_ts
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.json or {}
    email = data.get("email", "").lower().strip()
    pw = data.get("password", "")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT game_uid FROM users WHERE LOWER(TRIM(email))=? AND password_hash=?",
        (email, hash_pw(pw)),
    )
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "عذراً لا يوجد هذا الحساب في اللعبة أو كلمة المرور خاطئة."})

    clean_uid = str(row[0]).strip()
    now_ts = time.time()
    uid_last_seen[clean_uid] = now_ts
    c.execute(
        "UPDATE users SET is_online=1, last_seen=? WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (now_ts, clean_uid),
    )
    conn.commit()
    user = get_user_dict(conn, clean_uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/set_nickname", methods=["POST"])
def set_nickname():
    data = request.json or {}
    nickname = (data.get("nickname") or "").strip()
    uid = str(data.get("uid") or "").strip()
    if not nickname or not uid:
        return jsonify({"ok": False, "error": "اسم غير صالح."})

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET nickname=? WHERE TRIM(CAST(game_uid AS TEXT))=?", (nickname, uid))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/user/<uid>")
def refresh_user(uid):
    clean_uid = str(uid or "").strip()
    conn = sqlite3.connect(DB_PATH)
    user = get_user_dict(conn, clean_uid)
    conn.close()
    if not user:
        return jsonify({"ok": False, "error": "الحساب غير موجود"})
    return jsonify({"ok": True, "user": user})


@app.route("/api/friend/request", methods=["POST"])
def friend_request():
    data = request.json or {}
    s_uid = str(data.get("sender_uid") or "").strip()
    r_uid = str(data.get("receiver_uid") or "").strip()
    if not s_uid or not r_uid:
        return jsonify({"ok": False, "message": "أدخل ID صحيحاً."})
    if s_uid == r_uid:
        return jsonify({"ok": False, "message": "لا يمكنك إضافة نفسك!"})

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT game_uid, nickname FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (r_uid,),
    )
    target_row = c.fetchone()
    if not target_row:
        conn.close()
        return jsonify({"ok": False, "message": "لا يوجد مستخدم بهذا الايدي"})

    exact_r_uid = str(target_row[0]).strip()
    c.execute(
        """SELECT status FROM friends
           WHERE (TRIM(CAST(sender_uid AS TEXT))=? AND TRIM(CAST(receiver_uid AS TEXT))=?)
              OR (TRIM(CAST(sender_uid AS TEXT))=? AND TRIM(CAST(receiver_uid AS TEXT))=?)""",
        (s_uid, exact_r_uid, exact_r_uid, s_uid),
    )
    existing = c.fetchone()
    if existing:
        conn.close()
        if existing[0] == "accepted":
            return jsonify({"ok": False, "message": "هذا المستخدم صديقك بالفعل."})
        return jsonify({"ok": False, "message": "طلب الصداقة مرسل مسبقاً."})

    c.execute(
        "INSERT INTO friends (sender_uid, receiver_uid, status) VALUES (?, ?, 'pending')",
        (s_uid, exact_r_uid),
    )
    conn.commit()
    sender_name = _get_nickname_by_uid(s_uid)
    conn.close()

    r_sid = _resolve_sid_for_uid(exact_r_uid)
    if r_sid:
        socketio.emit(
            "new_friend_request",
            {"sender_uid": s_uid, "nickname": sender_name},
            room=r_sid,
        )

    return jsonify({"ok": True, "message": f"تم إرسال طلب الصداقة إلى {target_row[1]} بنجاح!"})


@app.route("/api/friend/requests/<uid>")
def get_requests(uid):
    clean_uid = str(uid or "").strip()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """SELECT TRIM(f.sender_uid), u.nickname FROM friends f
           JOIN users u ON TRIM(f.sender_uid) = TRIM(CAST(u.game_uid AS TEXT))
           WHERE TRIM(f.receiver_uid)=? AND f.status='pending'""",
        (clean_uid,),
    )
    reqs = [{"sender_uid": str(r[0]).strip(), "nickname": r[1]} for r in c.fetchall()]
    conn.close()
    return jsonify({"requests": reqs})


@app.route("/api/friend/accept", methods=["POST"])
def accept_friend():
    data = request.json or {}
    s_uid = str(data.get("sender_uid") or "").strip()
    r_uid = str(data.get("receiver_uid") or "").strip()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """UPDATE friends SET status='accepted'
           WHERE TRIM(sender_uid)=? AND TRIM(receiver_uid)=?""",
        (s_uid, r_uid),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/friend/cancel", methods=["POST"])
def cancel_friend_request():
    data = request.json or {}
    s_uid = str(data.get("sender_uid") or "").strip()
    r_uid = str(data.get("receiver_uid") or "").strip()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """DELETE FROM friends
           WHERE TRIM(sender_uid)=? AND TRIM(receiver_uid)=? AND status='pending'""",
        (s_uid, r_uid),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/friends/<uid>")
def list_friends(uid):
    clean_uid = str(uid or "").strip()
    now_ts = time.time()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """SELECT DISTINCT TRIM(CAST(u.game_uid AS TEXT)), u.nickname, u.is_online, u.avatar, u.last_seen
           FROM users u
           JOIN friends f ON (TRIM(CAST(u.game_uid AS TEXT)) = TRIM(f.sender_uid)
                          OR TRIM(CAST(u.game_uid AS TEXT)) = TRIM(f.receiver_uid))
           WHERE (TRIM(f.sender_uid)=? OR TRIM(f.receiver_uid)=?)
             AND f.status='accepted'
             AND TRIM(CAST(u.game_uid AS TEXT)) != ?""",
        (clean_uid, clean_uid, clean_uid),
    )
    friends = []
    for r in c.fetchall():
        f_uid = str(r[0]).strip()
        db_online = bool(r[2])
        last_seen_val = float(r[4] or uid_last_seen.get(f_uid, 0) or 0)
        has_socket = _resolve_sid_for_uid(f_uid) is not None
        is_really_online = has_socket or (db_online and (now_ts - last_seen_val <= 90))
        friends.append(
            {
                "game_uid": f_uid,
                "nickname": r[1],
                "is_online": is_really_online,
                "avatar": r[3] or "cat_face",
            }
        )
    conn.close()
    return jsonify({"friends": friends})


@app.route("/api/vault/equip_skin", methods=["POST"])
def equip_skin():
    data = request.json or {}
    uid = str(data.get("uid") or "").strip()
    skin = data.get("skin")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owned_skins FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})
    owned = [x for x in (row[0] or "").split(",") if x]
    if skin not in owned:
        conn.close()
        return jsonify({"ok": False, "error": "هذه اللبسة غير موجودة في خزنتك."})
    c.execute("UPDATE users SET skin=? WHERE TRIM(CAST(game_uid AS TEXT))=?", (skin, uid))
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/vault/equip_banner", methods=["POST"])
def equip_banner():
    data = request.json or {}
    uid = str(data.get("uid") or "").strip()
    banner = data.get("banner")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owned_banners FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})
    owned = [x for x in (row[0] or "").split(",") if x]
    if banner not in owned:
        conn.close()
        return jsonify({"ok": False, "error": "هذا البنر غير موجود في خزنتك."})
    c.execute("UPDATE users SET banner=? WHERE TRIM(CAST(game_uid AS TEXT))=?", (banner, uid))
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/vault/equip_avatar", methods=["POST"])
def equip_avatar():
    data = request.json or {}
    uid = str(data.get("uid") or "").strip()
    avatar = data.get("avatar")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owned_avatars FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (uid,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "الحساب غير موجود."})
    owned = [x for x in (row[0] or "").split(",") if x]
    if avatar not in owned:
        conn.close()
        return jsonify({"ok": False, "error": "هذا الافتار غير موجود في خزنتك."})
    c.execute("UPDATE users SET avatar=? WHERE TRIM(CAST(game_uid AS TEXT))=?", (avatar, uid))
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/skin", methods=["POST"])
def shop_skin():
    data = request.json or {}
    uid = str(data.get("uid") or "").strip()
    skin = data.get("skin")
    cost = int(data.get("cost", 0))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_skins FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (uid,))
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
        "UPDATE users SET gems=?, skin=?, owned_skins=? WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (gems, skin, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/emote", methods=["POST"])
def shop_emote():
    data = request.json or {}
    uid = str(data.get("uid") or "").strip()
    emote = data.get("emote")
    cost = int(data.get("cost", 150))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_emotes FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (uid,))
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
        "UPDATE users SET gems=?, owned_emotes=? WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (gems, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/banner", methods=["POST"])
def shop_banner():
    data = request.json or {}
    uid = str(data.get("uid") or "").strip()
    banner = data.get("banner")
    cost = int(data.get("cost", 120))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_banners FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (uid,))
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
        "UPDATE users SET gems=?, banner=?, owned_banners=? WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (gems, banner, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})


@app.route("/api/shop/avatar", methods=["POST"])
def shop_avatar():
    data = request.json or {}
    uid = str(data.get("uid") or "").strip()
    avatar = data.get("avatar")
    cost = int(data.get("cost", 100))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_avatars FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (uid,))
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
        "UPDATE users SET gems=?, avatar=?, owned_avatars=? WHERE TRIM(CAST(game_uid AS TEXT))=?",
        (gems, avatar, ",".join(owned_list), uid),
    )
    conn.commit()
    user = get_user_dict(conn, uid)
    conn.close()
    return jsonify({"ok": True, "user": user})
# ==========================================
# 3. أحداث Socket.IO للعب الأونلاين والفريق (Squad)
# ==========================================
def _build_squad_payload(leader_uid: str):
    leader = str(leader_uid or "").strip()
    members = [str(m).strip() for m in me.squads.get(leader, [leader]) if str(m).strip()]
    if leader not in members:
        members.insert(0, leader)
    me.squads[leader] = members
    detailed = [
        {
            "uid": m_uid,
            "nickname": _get_nickname_by_uid(m_uid),
            "is_leader": (m_uid == leader),
        }
        for m_uid in members
    ]
    return {"leader_uid": leader, "members": members, "detailed": detailed}


def _broadcast_squad(leader_uid: str):
    payload = _build_squad_payload(leader_uid)
    for m_uid in payload["members"]:
        sid = _resolve_sid_for_uid(m_uid)
        if sid:
            socketio.emit("squad_updated", payload, room=sid)


def _flush_pending_invites(uid: str):
    clean_uid = str(uid or "").strip()
    sid = _resolve_sid_for_uid(clean_uid)
    if not sid or clean_uid not in pending_invites_by_uid:
        return
    invites = pending_invites_by_uid.pop(clean_uid, [])
    for inv in invites:
        socketio.emit("receive_squad_invite", inv, room=sid)


def _start_match_loop(match_id: str):
    def _runner():
        while match_id in me.active_matches:
            room_obj = me.active_matches.get(match_id)
            if not room_obj:
                break
            try:
                socketio.emit(
                    "state_update",
                    {
                        "players": room_obj.players,
                        "rooms": room_obj.dorm_rooms,
                        "monster": room_obj.monster,
                    },
                    room=match_id,
                )
            except Exception:
                break
            time.sleep(0.4)

    threading.Thread(target=_runner, daemon=True).start()


@socketio.on("user_online")
def on_user_online(data):
    uid = str((data or {}).get("uid") or "").strip()
    if not uid:
        return
    _mark_user_online(uid, request.sid)
    _flush_pending_invites(uid)


@socketio.on("ping_online")
def on_ping_online(data):
    uid = str((data or {}).get("uid") or "").strip()
    if not uid:
        uid = me.online_sid_to_uid.get(request.sid, "")
    if uid:
        _mark_user_online(uid, request.sid)
        _flush_pending_invites(uid)


@socketio.on("disconnect")
def on_disconnect():
    uid = me.online_sid_to_uid.pop(request.sid, None)
    if uid:
        if me.uid_to_sid.get(uid) == request.sid:
            me.uid_to_sid.pop(uid, None)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "UPDATE users SET is_online=0 WHERE TRIM(CAST(game_uid AS TEXT))=?",
            (uid,),
        )
        conn.commit()
        conn.close()


@socketio.on("squad_invite")
def on_squad_invite(data):
    to_uid = str((data or {}).get("to_uid") or "").strip()
    from_uid = str((data or {}).get("from_uid") or "").strip()
    from_name = ((data or {}).get("from_name") or "").strip() or _get_nickname_by_uid(from_uid)
    if not to_uid or not from_uid:
        return

    _mark_user_online(from_uid, request.sid)
    payload = {"from_uid": from_uid, "from_name": from_name, "to_uid": to_uid}
    to_sid = _resolve_sid_for_uid(to_uid)
    if to_sid:
        socketio.emit("receive_squad_invite", payload, room=to_sid)
    else:
        pending_invites_by_uid.setdefault(to_uid, []).append(payload)


@socketio.on("squad_response")
def on_squad_response(data):
    accepted = bool((data or {}).get("accepted"))
    leader = str((data or {}).get("leader_uid") or "").strip()
    member = str((data or {}).get("member_uid") or "").strip()
    member_name = ((data or {}).get("member_name") or "").strip() or _get_nickname_by_uid(member)
    _mark_user_online(member, request.sid)
    leader_sid = _resolve_sid_for_uid(leader)

    if not accepted:
        if leader_sid:
            socketio.emit(
                "squad_invite_declined",
                {"member_uid": member, "member_name": member_name},
                room=leader_sid,
            )
        return

    if not leader or not member:
        return

    me.squads.setdefault(leader, [leader])
    if member not in me.squads[leader]:
        me.squads[leader].append(member)
    me.squads[member] = me.squads[leader]

    _broadcast_squad(leader)


@socketio.on("kick_squad_member")
def on_kick_squad_member(data):
    leader = str((data or {}).get("leader_uid") or "").strip()
    target = str((data or {}).get("target_uid") or "").strip()
    if not leader or not target or leader == target:
        return

    squad_list = me.squads.get(leader, [leader])
    if target in squad_list:
        squad_list.remove(target)
    me.squads[leader] = squad_list
    me.squads[target] = [target]

    kicked_sid = _resolve_sid_for_uid(target)
    if kicked_sid:
        socketio.emit("squad_kicked", {"by_uid": leader}, room=kicked_sid)
        socketio.emit("squad_updated", _build_squad_payload(target), room=kicked_sid)

    _broadcast_squad(leader)


def _try_start_match_for_mode(mode: str):
    with match_lock:
        if not hasattr(me, "queues") or not isinstance(me.queues, dict):
            me.queues = {}
        if mode not in me.queues:
            me.queues[mode] = []

        seen = []
        for u in me.queues[mode]:
            cu = str(u).strip()
            if cu and cu not in seen:
                seen.append(cu)
        me.queues[mode] = seen

        if len(me.queues[mode]) >= 2:
            p1 = me.queues[mode].pop(0)
            p2 = me.queues[mode].pop(0)
            queue_joined_at.pop(p1, None)
            queue_joined_at.pop(p2, None)

            match_players = [p1, p2]
            match_id = str(uuid.uuid4())[:8]
            room_obj = me.MatchRoom(match_id, mode, match_players)
            me.active_matches[match_id] = room_obj

            found_payload = {"match_id": match_id, "mode": mode, "players": match_players}
            state_payload = {
                "players": room_obj.players,
                "rooms": room_obj.dorm_rooms,
                "monster": room_obj.monster,
            }

            for p_uid in match_players:
                sid = _resolve_sid_for_uid(p_uid)
                if sid:
                    join_room(match_id, sid=sid)
                    socketio.emit("match_found", found_payload, room=sid)
                    socketio.emit("state_update", state_payload, room=sid)

            socketio.emit("match_found", found_payload, room=match_id)
            socketio.emit("state_update", state_payload, room=match_id)
            _start_match_loop(match_id)


@socketio.on("join_queue")
def on_join_queue(data):
    uid = str((data or {}).get("uid") or "").strip()
    mode = str((data or {}).get("mode") or "1v1").strip()
    if not uid:
        return
    if not hasattr(me, "queues") or not isinstance(me.queues, dict):
        me.queues = {}
    if mode not in me.queues:
        me.queues[mode] = []

    _mark_user_online(uid, request.sid)
    join_room(f"queue_{mode}", sid=request.sid)

    group = [str(x).strip() for x in me.squads.get(uid, [uid]) if str(x).strip()]
    if uid not in group:
        group.insert(0, uid)

    now_ts = time.time()
    for member in group:
        for q_mode in list(me.queues.keys()):
            if member in me.queues[q_mode]:
                me.queues[q_mode].remove(member)
        queue_joined_at.setdefault(member, now_ts)
        me.queues[mode].append(member)

    _try_start_match_for_mode(mode)
@socketio.on("enter_match_room")
def on_enter_match_room(data):
    match_id = str((data or {}).get("match_id") or "").strip()
    uid = str((data or {}).get("uid") or "").strip()
    if match_id and match_id in me.active_matches:
        join_room(match_id)
        if uid:
            _mark_user_online(uid, request.sid)
        room_obj = me.active_matches[match_id]
        emit(
            "state_update",
            {
                "players": room_obj.players,
                "rooms": room_obj.dorm_rooms,
                "monster": room_obj.monster,
            },
            room=request.sid,
        )


@socketio.on("leave_queue")
def on_leave_queue(data):
    uid = str((data or {}).get("uid") or "").strip()
    mode = str((data or {}).get("mode") or "").strip()
    queue_joined_at.pop(uid, None)
    if hasattr(me, "queues") and isinstance(me.queues, dict):
        if mode and mode in me.queues and uid in me.queues[mode]:
            me.queues[mode].remove(uid)
        else:
            for q_mode in list(me.queues.keys()):
                if uid in me.queues[q_mode]:
                    me.queues[q_mode].remove(uid)


@socketio.on("player_action")
def on_player_action(data):
    m = me.active_matches.get(str((data or {}).get("match_id") or "").strip())
    if not m:
        return
    uid = str((data or {}).get("uid") or "").strip()
    p = m.players.get(uid)
    if not p or not p["alive"]:
        return
    act = (data or {}).get("action")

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
# 4. بوت تيليغرام ولوحة المطورين لـ @raouf100K
# ==========================================
@bot.message_handler(commands=["start"])
def send_welcome(message):
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(
            "🎮 العب أونلاين الآن (داخل تيليغرام)",
            web_app=WebAppInfo(url=WEBAPP_URL),
        )
    )
    markup.add(InlineKeyboardButton("🌐 فتح في متصفح كروم", url=WEBAPP_URL))
    if is_developer(message):
        markup.add(InlineKeyboardButton("🛠️ لوحة المطورين", callback_data="dev_panel"))

    bot.send_message(
        message.chat.id,
        "🐱 أهلاً بك في **Haunted Cats Online**!\n"
        "اللعبة أونلاين بالكامل بالعرض: أنشئ حسابك، اجمع أصدقاءك في فريق، واهرب إلى الغرف قبل وصول صياد الأحلام!",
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
    bot.send_message(
        call.message.chat.id,
        "🆔 أدخل **آيدي الحساب (ID)** في اللعبة الذي تريد إرسال الجواهر إليه:",
        parse_mode="Markdown",
    )


@bot.message_handler(func=lambda m: m.from_user and m.from_user.id in dev_states)
def process_dev_steps(message):
    tg_id = message.from_user.id
    if not is_developer(message):
        dev_states.pop(tg_id, None)
        return

    state = dev_states[tg_id]
    text = (message.text or "").strip()

    if state["step"] == "waiting_uid":
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "SELECT TRIM(CAST(game_uid AS TEXT)), nickname, gems FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?",
            (text,),
        )
        row = c.fetchone()
        conn.close()
        if not row:
            bot.send_message(message.chat.id, "❌ لا يوجد حساب بهذا الـ ID في اللعبة. أرسل ID صحيحاً:")
            return
        state["target_uid"] = str(row[0]).strip()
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
        c.execute(
            "UPDATE users SET gems = gems + ? WHERE TRIM(CAST(game_uid AS TEXT))=?",
            (gems_to_add, target_uid),
        )
        conn.commit()
        c.execute("SELECT gems FROM users WHERE TRIM(CAST(game_uid AS TEXT))=?", (target_uid,))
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
