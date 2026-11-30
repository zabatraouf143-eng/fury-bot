import os
import time
import uuid
import random
import sqlite3
import threading
import hashlib
from flask import Flask, request, jsonify, render_template_string
from flask_socketio import SocketIO, emit, join_room, leave_room
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

# ==========================================
# الإعدادات الأساسية والتوكن
# ==========================================
BOT_TOKEN = "8925665338:AAE2rAkAOcsuztiF44wWJtHjROW6uLirk0c"
WEBAPP_URL = os.environ.get("RENDER_EXTERNAL_URL", "http://localhost:5000")

app = Flask(__name__)
app.config['SECRET_KEY'] = 'haunted_cats_online_secret_2026'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')
bot = telebot.TeleBot(BOT_TOKEN)

DB_PATH = "game_online.db"

# ==========================================
# 1. قاعدة البيانات (حسابات، صداقات، سكنات، رقصات)
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_uid TEXT UNIQUE,
        email TEXT UNIQUE,
        password_hash TEXT,
        nickname TEXT,
        level INTEGER DEFAULT 1,
        xp INTEGER DEFAULT 0,
        gems INTEGER DEFAULT 500,
        skin TEXT DEFAULT 'classic_cat',
        owned_skins TEXT DEFAULT 'classic_cat',
        owned_emotes TEXT DEFAULT 'wave,dance',
        is_online INTEGER DEFAULT 0,
        last_seen REAL DEFAULT 0
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS friends (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_uid TEXT,
        receiver_uid TEXT,
        status TEXT DEFAULT 'pending'
    )''')
    conn.commit()
    conn.close()

init_db()

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def generate_uid():
    return str(random.randint(10000000, 99999999))
# ==========================================
# 2. إدارة الغرف الأونلاين والسكواد والبحث (Matchmaking)
# ==========================================
online_sid_to_uid = {}
uid_to_sid = {}
squads = {}
queues = {
    "30p": [],
    "2p": []
}
active_matches = {}

class MatchRoom:
    def __init__(self, match_id, mode, player_uids):
        self.match_id = match_id
        self.mode = mode
        self.players = {}
        self.rooms_count = 30 if mode == "30p" else 4
        self.dorm_rooms = {}
        for i in range(self.rooms_count):
            self.dorm_rooms[i] = {
                "owner_uid": None,
                "door_hp": 1000,
                "door_max_hp": 1000,
                "door_lvl": 1,
                "bed_lvl": 1,
                "turrets": []
            }

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        for idx, uid in enumerate(player_uids):
            c.execute("SELECT nickname, skin FROM users WHERE game_uid=?", (uid,))
            row = c.fetchone()
            nick = row[0] if row else f"Cat_{uid[:4]}"
            skin = row[1] if row else "classic_cat"
            self.players[uid] = {
                "uid": uid,
                "nickname": nick,
                "skin": skin,
                "x": 150 + (idx % 10) * 40,
                "y": 300,
                "gold": 50,
                "energy": 0,
                "room_id": None,
                "sleeping": False,
                "alive": True,
                "emote": None,
                "emote_until": 0
            }
        conn.close()

        self.monster = {
            "x": 50,
            "y": 300,
            "hp": 3000 if mode == "30p" else 1500,
            "max_hp": 3000 if mode == "30p" else 1500,
            "level": 1,
            "xp": 0,
            "target_room": None,
            "enraged": False
        }
        self.start_time = time.time()
        self.running = True

    def tick(self):
        if not self.running:
            return
        now = time.time()

        for uid, p in self.players.items():
            if not p["alive"]:
                continue
            if p["emote"] and now > p["emote_until"]:
                p["emote"] = None
            if p["sleeping"] and p["room_id"] is not None:
                room = self.dorm_rooms[p["room_id"]]
                p["gold"] += (2 ** (room["bed_lvl"] - 1)) * 4
                if room["bed_lvl"] >= 3:
                    p["energy"] += (room["bed_lvl"] - 2) * 2

        occupied_rooms = [rid for rid, r in self.dorm_rooms.items() if r["owner_uid"] and self.players[r["owner_uid"]]["alive"]]
        if not occupied_rooms:
            self.running = False
            socketio.emit("match_over", {"winner": "monster", "reason": "تم القضاء على جميع القطط!"}, room=self.match_id)
            return

        if self.monster["target_room"] not in occupied_rooms:
            self.monster["target_room"] = random.choice(occupied_rooms)

        target_rid = self.monster["target_room"]
        target_x = 120 + (target_rid % 6) * 140
        target_y = 120 if target_rid < (self.rooms_count // 2) else 460

        dx = target_x - self.monster["x"]
        dy = target_y - self.monster["y"]
        dist = (dx**2 + dy**2) ** 0.5

        if dist > 25:
            speed = 12 + self.monster["level"] * 1.5
            self.monster["x"] += (dx / dist) * speed
            self.monster["y"] += (dy / dist) * speed
        else:
            room = self.dorm_rooms[target_rid]
            dmg = 35 * (1.35 ** (self.monster["level"] - 1))
            room["door_hp"] -= dmg
            self.monster["xp"] += 15
            if self.monster["xp"] >= self.monster["level"] * 100:
                self.monster["level"] += 1
                self.monster["max_hp"] += 1200
                self.monster["hp"] = self.monster["max_hp"]

            if self.monster["hp"] < self.monster["max_hp"] * 0.25:
                self.monster["x"] = 40
                self.monster["y"] = 300
                self.monster["hp"] = min(self.monster["max_hp"], self.monster["hp"] + 400)
                self.monster["target_room"] = random.choice(occupied_rooms)

            if room["door_hp"] <= 0:
                victim_uid = room["owner_uid"]
                if victim_uid:
                    self.players[victim_uid]["alive"] = False
                room["owner_uid"] = None
                self.monster["target_room"] = None

        for rid, room in self.dorm_rooms.items():
            if not room["owner_uid"] or not room["turrets"]:
                continue
            rx = 120 + (rid % 6) * 140
            ry = 120 if rid < (self.rooms_count // 2) else 460
            d_to_monster = ((rx - self.monster["x"])**2 + (ry - self.monster["y"])**2) ** 0.5
            if d_to_monster <= 220:
                for t_lvl in room["turrets"]:
                    self.monster["hp"] -= (18 * (2 ** (t_lvl - 1)))

        if self.monster["hp"] <= 0:
            self.running = False
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            for uid, p in self.players.items():
                if p["alive"]:
                    c.execute("UPDATE users SET gems = gems + 100, xp = xp + 50, level = level + (CASE WHEN xp + 50 >= level * 100 THEN 1 ELSE 0 END) WHERE game_uid=?", (uid,))
            conn.commit()
            conn.close()
            socketio.emit("match_over", {"winner": "cats", "reason": "تم القضاء على صياد الأحلام! (+100 جوهرة)"}, room=self.match_id)
            return

        socketio.emit("state_update", {
            "players": self.players,
            "rooms": self.dorm_rooms,
            "monster": self.monster
        }, room=self.match_id)

def game_loop_worker():
    while True:
        time.sleep(0.5)
        for mid in list(active_matches.keys()):
            m = active_matches[mid]
            if m.running:
                m.tick()
            else:
                del active_matches[mid]

threading.Thread(target=game_loop_worker, daemon=True).start()
<script>
const socket = io();
let authMode = 'register';
let currentUser = null;
let selectedMode = '30p';
let queueInterval = null;
let queueSeconds = 0;
let currentMatchId = null;
let latestGameState = null;

const SKIN_EMOJIS = {
  'classic_cat': '🐱',
  'ninja_cat': '🥷',
  'king_cat': '🦁'
};

const EMOTE_NAMES = {
  'wave': '👋 تحية',
  'dance': '💃 رقصة',
  'victory': '🕺 رقصة النصر'
};

function switchScreen(id) {
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  document.getElementById(id).classList.add('active');
}

function openModal(id) { document.getElementById(id).classList.add('open'); }
function closeModals() { document.querySelectorAll('.modal').forEach(m => m.classList.remove('open')); }

function showAuthForm(mode) {
  authMode = mode;
  document.getElementById('auth-title').innerText = mode === 'register' ? 'إنشاء حساب جديد' : 'استرداد حساب';
  document.getElementById('auth-msg').innerText = '';
  switchScreen('screen-auth-form');
}

async function submitAuth() {
  const email = document.getElementById('auth-email').value.trim();
  const password = document.getElementById('auth-pass').value.trim();
  const msgEl = document.getElementById('auth-msg');
  if (!email || !password) { msgEl.innerText = 'يرجى ملء جميع الحقول'; return; }

  const endpoint = authMode === 'register' ? '/api/register' : '/api/login';
  const res = await fetch(endpoint, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email, password})
  });
  const data = await res.json();
  if (!data.ok) {
    msgEl.innerText = data.error;
    return;
  }
  currentUser = data.user;
  if (authMode === 'register') {
    switchScreen('screen-nickname');
  } else {
    enterLobby();
  }
}

async function saveNickname() {
  const nickname = document.getElementById('new-nickname').value.trim();
  if (!nickname) { document.getElementById('nick-msg').innerText = 'أدخل اسماً صالحاً'; return; }
  const res = await fetch('/api/set_nickname', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({uid: currentUser.game_uid, nickname})
  });
  const data = await res.json();
  if (data.ok) {
    currentUser.nickname = nickname;
    alert('مرحباً بك في اللعبة يا ' + nickname + '!');
    enterLobby();
  }
}

function enterLobby() {
  switchScreen('screen-lobby');
  updateLobbyUI();
  socket.emit('user_online', {uid: currentUser.game_uid});
}

function updateLobbyUI() {
  document.getElementById('lobby-name').innerText = currentUser.nickname;
  document.getElementById('lobby-uid').innerText = currentUser.game_uid;
  document.getElementById('lobby-gems').innerText = currentUser.gems;
  document.getElementById('cat-emoji').innerText = SKIN_EMOJIS[currentUser.skin] || '🐱';

  const wheel = document.getElementById('emote-wheel');
  wheel.innerHTML = '';
  currentUser.owned_emotes.split(',').forEach(em => {
    if (!em) return;
    const btn = document.createElement('button');
    btn.className = 'emote-btn';
    btn.innerText = EMOTE_NAMES[em] || em;
    btn.onclick = (e) => { e.stopPropagation(); triggerLobbyEmote(em); };
    wheel.appendChild(btn);
  });
}

function openProfileModal() {
  document.getElementById('prof-name').innerText = currentUser.nickname;
  document.getElementById('prof-uid').innerText = currentUser.game_uid;
  document.getElementById('prof-lvl').innerText = 'Level ' + currentUser.level;
  document.getElementById('prof-skin').innerText = currentUser.skin;
  openModal('modal-profile');
}

function toggleEmoteWheel() {
  const w = document.getElementById('emote-wheel');
  w.style.display = w.style.display === 'flex' ? 'none' : 'flex';
}

function triggerLobbyEmote(em) {
  const bubble = document.getElementById('emote-bubble');
  bubble.innerText = EMOTE_NAMES[em] || em;
  bubble.style.display = 'block';
  setTimeout(() => { bubble.style.display = 'none'; }, 2500);
}

function selectMode(mode) {
  selectedMode = mode;
  document.getElementById('mode-30p').classList.toggle('selected', mode === '30p');
  document.getElementById('mode-2p').classList.toggle('selected', mode === '2p');
}

async function sendFriendRequest() {
  const target_uid = document.getElementById('friend-id-input').value.trim();
  const res = await fetch('/api/friend/request', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({sender_uid: currentUser.game_uid, receiver_uid: target_uid})
  });
  const data = await res.json();
  document.getElementById('friend-msg').innerText = data.message;
}

async function openRequestsModal() {
  const res = await fetch('/api/friend/requests/' + currentUser.game_uid);
  const data = await res.json();
  const list = document.getElementById('requests-list');
  list.innerHTML = data.requests.length ? '' : '<p style="text-align:center;">لا توجد طلبات صداقة حالياً</p>';
  data.requests.forEach(r => {
    list.innerHTML += `<div class="list-item"><span>${r.nickname} (${r.sender_uid})</span><button class="emote-btn" onclick="acceptFriend('${r.sender_uid}')">قبول</button></div>`;
  });
  openModal('modal-requests');
}

async function acceptFriend(sender_uid) {
  await fetch('/api/friend/accept', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({sender_uid, receiver_uid: currentUser.game_uid})
  });
  openRequestsModal();
}

async function openSquadFriendsModal() {
  const res = await fetch('/api/friends/' + currentUser.game_uid);
  const data = await res.json();
  const list = document.getElementById('friends-list');
  list.innerHTML = data.friends.length ? '' : '<p style="text-align:center;">لا يوجد أصدقاء بعد</p>';
  data.friends.forEach(f => {
    const status = f.is_online ? '🟢 متصل' : '⚫ غير متصل';
    const inviteBtn = f.is_online ? `<button class="emote-btn" onclick="inviteToSquad('${f.game_uid}')">دعوة للسكواد</button>` : '';
    list.innerHTML += `<div class="list-item"><span>${f.nickname} (${status})</span>${inviteBtn}</div>`;
  });
  openModal('modal-squad');
}

function inviteToSquad(friend_uid) {
  socket.emit('squad_invite', {from_uid: currentUser.game_uid, from_name: currentUser.nickname, to_uid: friend_uid});
  alert('تم إرسال دعوة السكواد!');
}

socket.on('receive_squad_invite', (data) => {
  if (confirm(`اللاعب ${data.from_name} يدعوك للانضمام إلى السكواد! هل توافق؟`)) {
    socket.emit('squad_accept', {leader_uid: data.from_uid, member_uid: currentUser.game_uid});
  }
});

socket.on('squad_updated', (data) => {
  document.getElementById('squad-badge').innerText = `السكواد: ${data.members.length} لاعبين جاهزين`;
});

async function buyGems() {
  const res = await fetch('/api/shop/gems', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({uid: currentUser.game_uid, amount: 500})
  });
  const data = await res.json();
  if (data.ok) { currentUser = data.user; updateLobbyUI(); }
}

async function equipOrBuySkin(skin, cost) {
  const res = await fetch('/api/shop/skin', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({uid: currentUser.game_uid, skin, cost})
  });
  const data = await res.json();
  if (data.ok) { currentUser = data.user; updateLobbyUI(); alert('تم تفعيل اللبسة!'); }
  else { alert(data.error); }
}

async function buyEmote(emote) {
  const res = await fetch('/api/shop/emote', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({uid: currentUser.game_uid, emote, cost: 150})
  });
  const data = await res.json();
  if (data.ok) { currentUser = data.user; updateLobbyUI(); alert('تم شراء الرقصة!'); }
  else { alert(data.error); }
}

function startMatchmaking() {
  openModal('modal-matchmaking');
  queueSeconds = 0;
  document.getElementById('queue-timer').innerText = '00:00';
  queueInterval = setInterval(() => {
    queueSeconds++;
    const m = String(Math.floor(queueSeconds / 60)).padStart(2, '0');
    const s = String(queueSeconds % 60).padStart(2, '0');
    document.getElementById('queue-timer').innerText = `${m}:${s}`;
  }, 1000);
  socket.emit('join_queue', {uid: currentUser.game_uid, mode: selectedMode});
}

function cancelMatchmaking() {
  clearInterval(queueInterval);
  closeModals();
  socket.emit('leave_queue', {uid: currentUser.game_uid, mode: selectedMode});
}

socket.on('match_found', (data) => {
  clearInterval(queueInterval);
  closeModals();
  currentMatchId = data.match_id;
  switchScreen('screen-game');
});

function gameAction(action) {
  if (!currentMatchId) return;
  socket.emit('player_action', {match_id: currentMatchId, uid: currentUser.game_uid, action});
}

socket.on('state_update', (state) => {
  latestGameState = state;
  const me = state.players[currentUser.game_uid];
  if (me) {
    document.getElementById('hud-gold').innerText = Math.floor(me.gold);
    document.getElementById('hud-energy').innerText = Math.floor(me.energy);
  }
  document.getElementById('hud-mlvl').innerText = state.monster.level;
  document.getElementById('hud-mhp').innerText = Math.max(0, Math.floor(state.monster.hp));
  renderCanvas();
});

socket.on('match_over', (data) => {
  alert(data.reason);
  currentMatchId = null;
  switchScreen('screen-lobby');
});

function renderCanvas() {
  if (!latestGameState) return;
  const canvas = document.getElementById('gameCanvas');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  const rooms = latestGameState.rooms;
  Object.keys(rooms).forEach(rid => {
    const r = rooms[rid];
    const idx = parseInt(rid);
    const rx = 70 + (idx % 6) * 120;
    const ry = idx < (Object.keys(rooms).length / 2) ? 40 : 380;

    ctx.strokeStyle = r.owner_uid ? '#06d6a0' : '#3d4875';
    ctx.lineWidth = 3;
    ctx.strokeRect(rx, ry, 100, 120);

    ctx.fillStyle = '#fb5607';
    ctx.fillRect(rx + 30, ry + (ry < 250 ? 115 : -5), 40, 10);
    ctx.fillStyle = '#fff';
    ctx.font = '11px sans-serif';
    ctx.fillText(`غرفة ${idx+1} | أبراج:${r.turrets.length}`, rx + 8, ry + 20);
    if (r.owner_uid) {
      ctx.fillText(`باب HP:${Math.floor(r.door_hp)}`, rx + 10, ry + 40);
    }
  });

  Object.values(latestGameState.players).forEach(p => {
    if (!p.alive) return;
    ctx.font = '26px sans-serif';
    ctx.fillText(SKIN_EMOJIS[p.skin] || '🐱', p.x, p.y);
    ctx.font = '12px sans-serif';
    ctx.fillStyle = '#ffbe0b';
    ctx.fillText(p.nickname, p.x - 10, p.y - 25);
  });

  const m = latestGameState.monster;
  ctx.font = '36px sans-serif';
  ctx.fillText('👹', m.x, m.y);
}
</script>
</body>
</html>
"""
# ==========================================
# 4. مسارات API للتسجيل، الاسترداد، الأصدقاء، والمتجر
# ==========================================
@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route("/api/register", methods=["POST"])
def register():
    data = request.json
    email = data.get("email", "").lower().strip()
    pw = data.get("password", "")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE email=?", (email,))
    if c.fetchone():
        conn.close()
        return jsonify({"ok": False, "error": "هذا الجيميل مسجل مسبقاً! اختر استرداد حساب."})
    uid = generate_uid()
    c.execute("INSERT INTO users (game_uid, email, password_hash, nickname) VALUES (?, ?, ?, ?)",
              (uid, email, hash_pw(pw), f"Cat_{uid[:4]}"))
    conn.commit()
    c.execute("SELECT game_uid, email, nickname, level, gems, skin, owned_skins, owned_emotes FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    conn.close()
    return jsonify({"ok": True, "user": dict(zip(["game_uid","email","nickname","level","gems","skin","owned_skins","owned_emotes"], row))})

@app.route("/api/login", methods=["POST"])
def login():
    data = request.json
    email = data.get("email", "").lower().strip()
    pw = data.get("password", "")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT game_uid, email, nickname, level, gems, skin, owned_skins, owned_emotes FROM users WHERE email=? AND password_hash=?",
              (email, hash_pw(pw)))
    row = c.fetchone()
    conn.close()
    if not row:
        return jsonify({"ok": False, "error": "عذراً لا يوجد هذا الحساب في اللعبة أو كلمة المرور خاطئة."})
    return jsonify({"ok": True, "user": dict(zip(["game_uid","email","nickname","level","gems","skin","owned_skins","owned_emotes"], row))})

@app.route("/api/set_nickname", methods=["POST"])
def set_nickname():
    data = request.json
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET nickname=? WHERE game_uid=?", (data["nickname"], data["uid"]))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

@app.route("/api/friend/request", methods=["POST"])
def friend_request():
    data = request.json
    s_uid, r_uid = data["sender_uid"], data["receiver_uid"]
    if s_uid == r_uid:
        return jsonify({"ok": False, "message": "لا يمكنك إضافة نفسك!"})
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE game_uid=?", (r_uid,))
    if not c.fetchone():
        conn.close()
        return jsonify({"ok": False, "message": "لا يوجد لاعب بهذا الـ ID!"})
    c.execute("INSERT INTO friends (sender_uid, receiver_uid, status) VALUES (?, ?, 'pending')", (s_uid, r_uid))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "message": "تم إرسال طلب الصداقة بنجاح!"})

@app.route("/api/friend/requests/<uid>")
def get_requests(uid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT f.sender_uid, u.nickname FROM friends f JOIN users u ON f.sender_uid = u.game_uid WHERE f.receiver_uid=? AND f.status='pending'", (uid,))
    reqs = [{"sender_uid": r[0], "nickname": r[1]} for r in c.fetchall()]
    conn.close()
    return jsonify({"requests": reqs})

@app.route("/api/friend/accept", methods=["POST"])
def accept_friend():
    data = request.json
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE friends SET status='accepted' WHERE sender_uid=? AND receiver_uid=?", (data["sender_uid"], data["receiver_uid"]))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

@app.route("/api/friends/<uid>")
def list_friends(uid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""SELECT u.game_uid, u.nickname, u.is_online FROM users u
                 JOIN friends f ON (u.game_uid = f.sender_uid OR u.game_uid = f.receiver_uid)
                 WHERE (f.sender_uid=? OR f.receiver_uid=?) AND f.status='accepted' AND u.game_uid != ?""", (uid, uid, uid))
    friends = [{"game_uid": r[0], "nickname": r[1], "is_online": bool(r[2])} for r in c.fetchall()]
    conn.close()
    return jsonify({"friends": friends})

@app.route("/api/shop/gems", methods=["POST"])
def shop_gems():
    data = request.json
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET gems = gems + ? WHERE game_uid=?", (data["amount"], data["uid"]))
    conn.commit()
    c.execute("SELECT game_uid, email, nickname, level, gems, skin, owned_skins, owned_emotes FROM users WHERE game_uid=?", (data["uid"],))
    row = c.fetchone()
    conn.close()
    return jsonify({"ok": True, "user": dict(zip(["game_uid","email","nickname","level","gems","skin","owned_skins","owned_emotes"], row))})

@app.route("/api/shop/skin", methods=["POST"])
def shop_skin():
    data = request.json
    uid, skin, cost = data["uid"], data["skin"], data["cost"]
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_skins FROM users WHERE game_uid=?", (uid,))
    gems, owned = c.fetchone()
    owned_list = owned.split(",")
    if skin not in owned_list:
        if gems < cost:
            conn.close()
            return jsonify({"ok": False, "error": "لا تملك جواهر كافية!"})
        gems -= cost
        owned_list.append(skin)
    c.execute("UPDATE users SET gems=?, skin=?, owned_skins=? WHERE game_uid=?", (gems, skin, ",".join(owned_list), uid))
    conn.commit()
    c.execute("SELECT game_uid, email, nickname, level, gems, skin, owned_skins, owned_emotes FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    conn.close()
    return jsonify({"ok": True, "user": dict(zip(["game_uid","email","nickname","level","gems","skin","owned_skins","owned_emotes"], row))})

@app.route("/api/shop/emote", methods=["POST"])
def shop_emote():
    data = request.json
    uid, emote, cost = data["uid"], data["emote"], data["cost"]
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT gems, owned_emotes FROM users WHERE game_uid=?", (uid,))
    gems, owned = c.fetchone()
    owned_list = owned.split(",")
    if emote not in owned_list:
        if gems < cost:
            conn.close()
            return jsonify({"ok": False, "error": "لا تملك جواهر كافية!"})
        gems -= cost
        owned_list.append(emote)
    c.execute("UPDATE users SET gems=?, owned_emotes=? WHERE game_uid=?", (gems, ",".join(owned_list), uid))
    conn.commit()
    c.execute("SELECT game_uid, email, nickname, level, gems, skin, owned_skins, owned_emotes FROM users WHERE game_uid=?", (uid,))
    row = c.fetchone()
    conn.close()
    return jsonify({"ok": True, "user": dict(zip(["game_uid","email","nickname","level","gems","skin","owned_skins","owned_emotes"], row))})

# ==========================================
# 5. أحداث Socket.IO للعب الأونلاين والسكواد
# ==========================================
@socketio.on("user_online")
def on_user_online(data):
    uid = data["uid"]
    online_sid_to_uid[request.sid] = uid
    uid_to_sid[uid] = request.sid
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET is_online=1 WHERE game_uid=?", (uid,))
    conn.commit()
    conn.close()

@socketio.on("disconnect")
def on_disconnect():
    uid = online_sid_to_uid.pop(request.sid, None)
    if uid:
        uid_to_sid.pop(uid, None)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("UPDATE users SET is_online=0 WHERE game_uid=?", (uid,))
        conn.commit()
        conn.close()

@socketio.on("squad_invite")
def on_squad_invite(data):
    to_sid = uid_to_sid.get(data["to_uid"])
    if to_sid:
        emit("receive_squad_invite", data, room=to_sid)

@socketio.on("squad_accept")
def on_squad_accept(data):
    leader = data["leader_uid"]
    member = data["member_uid"]
    squads.setdefault(leader, [leader])
    if member not in squads[leader]:
        squads[leader].append(member)
    for m_uid in squads[leader]:
        sid = uid_to_sid.get(m_uid)
        if sid:
            emit("squad_updated", {"members": squads[leader]}, room=sid)

@socketio.on("join_queue")
def on_join_queue(data):
    uid = data["uid"]
    mode = data["mode"]
    group = squads.get(uid, [uid])
    for member in group:
        if member not in queues[mode]:
            queues[mode].append(member)

    needed = 2
    if len(queues[mode]) >= needed:
        batch_size = 30 if mode == "30p" else 2
        match_players = queues[mode][:batch_size]
        queues[mode] = queues[mode][batch_size:]
        match_id = str(uuid.uuid4())[:8]
        active_matches[match_id] = MatchRoom(match_id, mode, match_players)
        for p_uid in match_players:
            sid = uid_to_sid.get(p_uid)
            if sid:
                join_room(match_id, sid=sid)
                emit("match_found", {"match_id": match_id}, room=sid)

@socketio.on("leave_queue")
def on_leave_queue(data):
    uid = data["uid"]
    mode = data["mode"]
    if uid in queues[mode]:
        queues[mode].remove(uid)

@socketio.on("player_action")
def on_player_action(data):
    m = active_matches.get(data["match_id"])
    if not m:
        return
    uid = data["uid"]
    p = m.players.get(uid)
    if not p or not p["alive"]:
        return
    act = data["action"]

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
# 6. بوت تيليغرام (يفتح اللعبة أونلاين)
# ==========================================
@bot.message_handler(commands=["start"])
def send_welcome(message):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🎮 العب أونلاين الآن (داخل تيليغرام)", web_app=WebAppInfo(url=WEBAPP_URL)))
    markup.add(InlineKeyboardButton("🌐 فتح في متصفح كروم", url=WEBAPP_URL))
    bot.send_message(
        message.chat.id,
        "🐱 أهلاً بك في **Haunted Cats Online**!\n"
        "اللعبة أونلاين بالكامل: أنشئ حسابك، اجمع أصدقاءك في سكواد، واهرب إلى الغرف قبل وصول صياد الأحلام!",
        parse_mode="Markdown",
        reply_markup=markup
    )

def run_bot():
    bot.infinity_polling(skip_pending=True)

if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    socketio.run(app, host="0.0.0.0", port=port, allow_unsafe_werkzeug=True)
