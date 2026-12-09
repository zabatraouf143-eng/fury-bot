import os
import time
import threading
import requests
from flask import Flask, request, jsonify, render_template_string

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8925665338:AAE2rAkAOcsuztiF44wWJtHjROW6uLirk0c")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
PORT = int(os.getenv("PORT", 5000))
WORLD_W = 1600
WORLD_H = 1100

app = Flask(__name__)

rooms_state = {}
state_lock = threading.Lock()


def get_current_minute_bucket():
    now = int(time.time())
    minute_ts = (now // 60) * 60
    readable_key = time.strftime("%Y-%m-%d-%H-%M", time.gmtime(minute_ts))
    return readable_key, minute_ts


def get_or_create_room(room_key, minute_ts):
    if room_key not in rooms_state:
        rooms_state[room_key] = {
            "room_key": room_key,
            "minute_timestamp": minute_ts,
            "created_at": time.time(),
            "players": {},
            "bullets": [],
        }
    return rooms_state[room_key]


def cleanup_old_rooms(current_minute_ts):
    stale_keys = [
        k for k, v in rooms_state.items()
        if (current_minute_ts - v["minute_timestamp"]) > 120
    ]
    for k in stale_keys:
        del rooms_state[k]


GAME_HTML = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>ARENA ROYALE — لعبة أكشن أونلاين</title>
  <style>
    * { box-sizing: border-box; user-select: none; -webkit-user-select: none; }
    body { margin: 0; background: #0b0f19; color: #f8fafc; font-family: system-ui, sans-serif; overflow: hidden; }
    #lobby-bar {
      position: fixed; top: 0; left: 0; right: 0; height: 64px;
      background: rgba(15, 23, 42, 0.92); border-bottom: 1px solid rgba(148, 163, 184, 0.2);
      display: flex; align-items: center; justify-content: space-between; padding: 0 18px; z-index: 20; gap: 10px; flex-wrap: wrap;
    }
    .brand { font-weight: 800; font-size: 18px; color: #38bdf8; }
    .currencies { display: flex; align-items: center; gap: 10px; }
    .badge { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px; font-weight: 700; font-size: 13px; }
    .gems-badge { background: rgba(168, 85, 247, 0.2); color: #e9d5ff; }
    .gold-badge { background: rgba(245, 158, 11, 0.2); color: #fde68a; }
    .kills-badge { background: rgba(34, 197, 94, 0.18); color: #bbf7d0; }
    #lobby-overlay {
      position: fixed; inset: 64px 0 0 0; display: flex; align-items: center; justify-content: center;
      background: radial-gradient(circle at top, #1e293b 0%, #090d16 70%); z-index: 15; padding: 16px;
    }
    .lobby-card {
      width: 100%; max-width: 460px; background: rgba(15, 23, 42, 0.95);
      border: 1px solid rgba(56, 189, 248, 0.25); border-radius: 20px; padding: 26px 22px; text-align: center;
    }
    .lobby-card h1 { margin: 0 0 8px; font-size: 24px; }
    .lobby-card p { margin: 0 0 18px; color: #94a3b8; font-size: 14px; line-height: 1.6; }
    .input-group { margin-bottom: 16px; text-align: right; }
    .input-group label { display: block; font-size: 13px; color: #cbd5e1; margin-bottom: 6px; }
    .input-group input {
      width: 100%; padding: 12px 14px; border-radius: 12px; border: 1px solid #334155;
      background: #0f172a; color: #fff; font-size: 15px; outline: none;
    }
    .minute-box {
      background: rgba(30, 41, 59, 0.8); border: 1px solid rgba(148, 163, 184, 0.2);
      border-radius: 14px; padding: 12px; margin-bottom: 18px; font-size: 13px; color: #cbd5e1;
    }
    .minute-box strong { color: #38bdf8; font-size: 15px; }
    #start-btn {
      width: 100%; padding: 15px; border: none; border-radius: 14px;
      background: linear-gradient(135deg, #0284c7, #2563eb); color: #fff; font-size: 18px; font-weight: 800; cursor: pointer;
    }
    #game-canvas { display: block; width: 100vw; height: 100vh; cursor: crosshair; }
    #hud-info {
      position: fixed; bottom: 14px; right: 14px; background: rgba(15, 23, 42, 0.8);
      border: 1px solid rgba(148, 163, 184, 0.2); border-radius: 12px; padding: 8px 14px; font-size: 12px; z-index: 10; display: none;
    }
    #back-lobby-btn {
      position: fixed; bottom: 14px; left: 14px; background: rgba(239, 68, 68, 0.85);
      color: #fff; border: none; border-radius: 10px; padding: 9px 14px; font-weight: 700; cursor: pointer; z-index: 10; display: none;
    }
  </style>
</head>
<body>
  <div id="lobby-bar">
    <div class="brand">⚔️ ARENA ROYALE</div>
    <div class="currencies">
      <div class="badge gems-badge">💎 الجواهر: <span id="ui-gems">0</span></div>
      <div class="badge gold-badge">🪙 الذهب: <span id="ui-gold">0</span></div>
      <div class="badge kills-badge">🎯 النقاط: <span id="ui-score">0</span></div>
    </div>
  </div>

  <div id="lobby-overlay">
    <div class="lobby-card">
      <h1>لوبي المعركة الأونلاين</h1>
      <p>اجمع الجواهر والذهب، واشتبك مع اللاعبين. كل من يضغط <strong>زر البدء</strong> في نفس الدقيقة يدخل إلى نفس الجيم معاً!</p>
      <div class="input-group">
        <label for="player-name">اسم اللاعب</label>
        <input id="player-name" type="text" maxlength="16" placeholder="مثال: Fury_Pro" />
      </div>
      <div class="minute-box">
        غرفة الدقيقة الحالية: <strong id="lobby-minute-label">--:--</strong><br/>
        اللاعبون النشطون في هذه الدقيقة: <strong id="lobby-waiting-count">0</strong>
      </div>
      <button id="start-btn">🚀 زر البدء (دخول الجيم)</button>
    </div>
  </div>

  <canvas id="game-canvas"></canvas>
  <div id="hud-info">الحركة: <strong>WASD</strong> أو الأسهم • إطلاق النار: <strong>الماوس / Space</strong> • الغرفة: <span id="hud-room">-</span></div>
  <button id="back-lobby-btn">العودة للوبي</button>
  <script>
    const canvas = document.getElementById("game-canvas");
    const ctx = canvas.getContext("2d");

    function resizeCanvas() {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    }
    window.addEventListener("resize", resizeCanvas);
    resizeCanvas();

    let wallet = {
      gems: Number(localStorage.getItem("arena_gems") || "10"),
      gold: Number(localStorage.getItem("arena_gold") || "50"),
      score: Number(localStorage.getItem("arena_score") || "0"),
    };

    const nameInput = document.getElementById("player-name");
    nameInput.value = localStorage.getItem("arena_name") || ("Player_" + Math.floor(100 + Math.random() * 899));

    function updateWalletUI() {
      document.getElementById("ui-gems").textContent = wallet.gems;
      document.getElementById("ui-gold").textContent = wallet.gold;
      document.getElementById("ui-score").textContent = wallet.score;
      localStorage.setItem("arena_gems", wallet.gems);
      localStorage.setItem("arena_gold", wallet.gold);
      localStorage.setItem("arena_score", wallet.score);
    }
    updateWalletUI();

    const WORLD_W = 1600;
    const WORLD_H = 1100;
    let inMatch = false;
    let playerId = "p_" + Math.random().toString(36).slice(2, 10);
    let currentRoomKey = null;

    let me = { x: 500, y: 500, hp: 100, angle: 0, lastShot: 0 };
    let remotePlayers = {};
    let bullets = [];
    let pickups = [];

    function initPickups() {
      pickups = [];
      for (let i = 0; i < 18; i++) {
        pickups.push({
          id: "pk_" + i,
          type: i % 3 === 0 ? "gem" : "gold",
          x: 120 + Math.random() * (WORLD_W - 240),
          y: 120 + Math.random() * (WORLD_H - 240),
          active: true
        });
      }
    }
    initPickups();

    const keys = {};
    window.addEventListener("keydown", (e) => {
      keys[e.key.toLowerCase()] = true;
      if (e.code === "Space" && inMatch) { e.preventDefault(); shootBullet(); }
    });
    window.addEventListener("keyup", (e) => { keys[e.key.toLowerCase()] = false; });

    canvas.addEventListener("mousemove", (e) => {
      const camX = me.x - canvas.width / 2;
      const camY = me.y - canvas.height / 2;
      me.angle = Math.atan2((e.clientY + camY) - me.y, (e.clientX + camX) - me.x);
    });

    canvas.addEventListener("mousedown", (e) => {
      if (e.button === 0 && inMatch) shootBullet();
    });

    function shootBullet() {
      const now = Date.now();
      if (now - me.lastShot < 220) return;
      me.lastShot = now;
      bullets.push({
        id: "b_" + now + "_" + Math.random().toString(36).slice(2, 6),
        ownerId: playerId,
        x: me.x + Math.cos(me.angle) * 24,
        y: me.y + Math.sin(me.angle) * 24,
        vx: Math.cos(me.angle) * 11,
        vy: Math.sin(me.angle) * 11
      });
    }

    async function pollLobbyStatus() {
      if (inMatch) return;
      try {
        const res = await fetch("/api/lobby_status");
        const data = await res.json();
        document.getElementById("lobby-minute-label").textContent = data.room_key;
        document.getElementById("lobby-waiting-count").textContent = data.players_count;
      } catch (_) {}
    }
    pollLobbyStatus();
    setInterval(pollLobbyStatus, 2500);

    document.getElementById("start-btn").addEventListener("click", async () => {
      const pName = (nameInput.value || "Player").trim().slice(0, 16);
      localStorage.setItem("arena_name", pName);
      me.x = 250 + Math.random() * (WORLD_W - 500);
      me.y = 250 + Math.random() * (WORLD_H - 500);
      me.hp = 100;
      initPickups();

      const res = await fetch("/api/join_minute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          player_id: playerId, name: pName, x: me.x, y: me.y, hp: me.hp,
          score: wallet.score, gems: wallet.gems, gold: wallet.gold
        })
      });
      const data = await res.json();
      currentRoomKey = data.room_key;
      inMatch = true;
      document.getElementById("lobby-overlay").style.display = "none";
      document.getElementById("hud-info").style.display = "block";
      document.getElementById("back-lobby-btn").style.display = "block";
      document.getElementById("hud-room").textContent = currentRoomKey;
    });

    document.getElementById("back-lobby-btn").addEventListener("click", () => {
      inMatch = false;
      document.getElementById("lobby-overlay").style.display = "flex";
      document.getElementById("hud-info").style.display = "none";
      document.getElementById("back-lobby-btn").style.display = "none";
      pollLobbyStatus();
    });

    async function syncMatchState() {
      if (!inMatch) return;
      try {
        const res = await fetch("/api/tick", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            player_id: playerId, name: nameInput.value || "Player",
            x: me.x, y: me.y, hp: me.hp, angle: me.angle,
            score: wallet.score, gems: wallet.gems, gold: wallet.gold,
            bullets: bullets.filter(b => b.ownerId === playerId)
          })
        });
        const data = await res.json();
        currentRoomKey = data.room_key;
        document.getElementById("hud-room").textContent = currentRoomKey;
        remotePlayers = data.players || {};
        bullets = data.bullets || [];
      } catch (_) {}
    }
    setInterval(syncMatchState, 120);

    function updateLocalPhysics() {
      if (!inMatch) return;
      const speed = 5.2;
      let dx = 0, dy = 0;
      if (keys["w"] || keys["arrowup"]) dy -= 1;
      if (keys["s"] || keys["arrowdown"]) dy += 1;
      if (keys["a"] || keys["arrowleft"]) dx -= 1;
      if (keys["d"] || keys["arrowright"]) dx += 1;
      if (dx !== 0 || dy !== 0) {
        const len = Math.hypot(dx, dy);
        me.x = Math.max(28, Math.min(WORLD_W - 28, me.x + (dx / len) * speed));
        me.y = Math.max(28, Math.min(WORLD_H - 28, me.y + (dy / len) * speed));
      }
      for (const pk of pickups) {
        if (!pk.active) continue;
        if (Math.hypot(me.x - pk.x, me.y - pk.y) < 32) {
          pk.active = false;
          if (pk.type === "gem") { wallet.gems += 1; wallet.score += 15; }
          else { wallet.gold += 10; wallet.score += 5; }
          updateWalletUI();
          setTimeout(() => {
            pk.x = 120 + Math.random() * (WORLD_W - 240);
            pk.y = 120 + Math.random() * (WORLD_H - 240);
            pk.active = true;
          }, 5000);
        }
      }
      for (const b of bullets) {
        b.x += b.vx; b.y += b.vy;
        if (b.ownerId !== playerId && Math.hypot(me.x - b.x, me.y - b.y) < 22) {
          me.hp -= 10; b.x = -9999;
          if (me.hp <= 0) {
            me.hp = 100;
            me.x = 250 + Math.random() * (WORLD_W - 500);
            me.y = 250 + Math.random() * (WORLD_H - 500);
          }
        }
      }
      bullets = bullets.filter(b => b.x > 0 && b.x < WORLD_W && b.y > 0 && b.y < WORLD_H);
    }

    function renderGame() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (!inMatch) { requestAnimationFrame(renderGame); return; }
      updateLocalPhysics();
      const camX = me.x - canvas.width / 2;
      const camY = me.y - canvas.height / 2;
      ctx.save();
      ctx.translate(-camX, -camY);
      ctx.fillStyle = "#0f172a"; ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 4; ctx.strokeRect(0, 0, WORLD_W, WORLD_H);
      for (const pk of pickups) {
        if (!pk.active) continue;
        ctx.beginPath(); ctx.arc(pk.x, pk.y, 10, 0, Math.PI * 2);
        ctx.fillStyle = pk.type === "gem" ? "#c084fc" : "#fbbf24"; ctx.fill();
      }
      for (const b of bullets) {
        ctx.beginPath(); ctx.arc(b.x, b.y, 5, 0, Math.PI * 2);
        ctx.fillStyle = b.ownerId === playerId ? "#38bdf8" : "#f87171"; ctx.fill();
      }
      Object.values(remotePlayers).forEach((p) => {
        ctx.beginPath(); ctx.arc(p.x, p.y, 20, 0, Math.PI * 2);
        ctx.fillStyle = p.id === playerId ? "#22c55e" : "#ef4444"; ctx.fill();
        ctx.fillStyle = "#f8fafc"; ctx.font = "bold 12px sans-serif"; ctx.textAlign = "center";
        ctx.fillText((p.name || "Player") + " (" + p.hp + ")", p.x, p.y - 28);
      });
      ctx.restore();
      requestAnimationFrame(renderGame);
    }
    renderGame();
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(GAME_HTML)


@app.route("/api/lobby_status")
def lobby_status():
    room_key, minute_ts = get_current_minute_bucket()
    with state_lock:
        cleanup_old_rooms(minute_ts)
        room = get_or_create_room(room_key, minute_ts)
        now = time.time()
        active_count = sum(1 for p in room["players"].values() if now - p["last_seen"] < 15)
    return jsonify({"room_key": room_key, "players_count": active_count})


@app.route("/api/join_minute", methods=["POST"])
def join_minute():
    data = request.get_json(force=True, silent=True) or {}
    room_key, minute_ts = get_current_minute_bucket()
    pid = str(data.get("player_id") or f"p_{int(time.time()*1000)}")
    with state_lock:
        cleanup_old_rooms(minute_ts)
        room = get_or_create_room(room_key, minute_ts)
        room["players"][pid] = {
            "id": pid, "name": str(data.get("name") or "Player")[:16],
            "x": float(data.get("x", 500)), "y": float(data.get("y", 500)),
            "hp": int(data.get("hp", 100)), "score": int(data.get("score", 0)),
            "gems": int(data.get("gems", 0)), "gold": int(data.get("gold", 0)),
            "last_seen": time.time(),
        }
    return jsonify({"ok": True, "room_key": room_key})


@app.route("/api/tick", methods=["POST"])
def tick():
    data = request.get_json(force=True, silent=True) or {}
    room_key, minute_ts = get_current_minute_bucket()
    pid = str(data.get("player_id") or "")
    now = time.time()
    with state_lock:
        cleanup_old_rooms(minute_ts)
        room = get_or_create_room(room_key, minute_ts)
        if pid:
            room["players"][pid] = {
                "id": pid, "name": str(data.get("name") or "Player")[:16],
                "x": float(data.get("x", 500)), "y": float(data.get("y", 500)),
                "hp": int(data.get("hp", 100)), "score": int(data.get("score", 0)),
                "gems": int(data.get("gems", 0)), "gold": int(data.get("gold", 0)),
                "last_seen": now,
            }
        stale = [k for k, v in room["players"].items() if now - v["last_seen"] > 12]
        for k in stale:
            del room["players"][k]
        incoming = data.get("bullets") or []
        by_id = {b["id"]: b for b in room["bullets"] if now - b.get("ts", now) < 2.0}
        for b in incoming:
            if isinstance(b, dict) and b.get("id"):
                by_id[b["id"]] = {
                    "id": str(b["id"]), "ownerId": str(b.get("ownerId", pid)),
                    "x": float(b.get("x", 0)), "y": float(b.get("y", 0)),
                    "vx": float(b.get("vx", 0)), "vy": float(b.get("vy", 0)), "ts": now,
                }
        synced = []
        for b in by_id.values():
            nx, ny = b["x"] + b["vx"], b["y"] + b["vy"]
            if 0 <= nx <= WORLD_W and 0 <= ny <= WORLD_H:
                b["x"], b["y"] = nx, ny
                synced.append(b)
        room["bullets"] = synced[-120:]
        return jsonify({"room_key": room_key, "players": room["players"], "bullets": room["bullets"]})


def send_telegram_message(chat_id, text, game_url):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id, "text": text,
        "reply_markup": {"inline_keyboard": [[{"text": "🎮 العب الآن في المتصفح", "url": game_url}]]}
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print("Telegram send error:", e)


def telegram_polling_loop():
    if not BOT_TOKEN:
        return
    offset = None
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    while True:
        try:
            params = {"timeout": 25}
            if offset is not None:
                params["offset"] = offset
            data = requests.get(api_url, params=params, timeout=30).json()
            if data.get("ok"):
                for upd in data.get("result", []):
                    offset = upd["update_id"] + 1
                    msg = upd.get("message") or {}
                    chat_id = (msg.get("chat") or {}).get("id")
                    if chat_id:
                        game_link = PUBLIC_BASE_URL or "https://YOUR-RENDER-SERVICE.onrender.com/"
                        txt = f"⚔️ أهلاً بك في ARENA ROYALE!\n💎 اجمع الجواهر والذهب.\n⏱️ نفس الدقيقة تجمعك مع اللاعبين.\n🔗 الرابط:\n{game_link}"
                        send_telegram_message(chat_id, txt, game_link)
        except Exception as e:
            print("Telegram polling error:", e)
            time.sleep(3)


threading.Thread(target=telegram_polling_loop, daemon=True).start()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=False)
