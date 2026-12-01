import time
import random
import sqlite3
import threading

socketio = None
DB_PATH = "game_online.db"
get_user_dict = None

online_sid_to_uid = {}
uid_to_sid = {}
squads = {}
queues = {
    "30p": [],
    "2p": [],
}
active_matches = {}
_loop_started = False


def init_engine(socketio_instance, db_path, user_dict_fn):
    global socketio, DB_PATH, get_user_dict, _loop_started
    socketio = socketio_instance
    DB_PATH = db_path
    get_user_dict = user_dict_fn
    if not _loop_started:
        _loop_started = True
        threading.Thread(target=_game_loop_worker, daemon=True).start()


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
                "turrets": [],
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
                "emote_until": 0,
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
            "enraged": False,
        }
        self.start_time = time.time()
        self.running = True

    def tick(self):
        if not self.running or socketio is None:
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

        occupied_rooms = [
            rid
            for rid, r in self.dorm_rooms.items()
            if r["owner_uid"] and self.players[r["owner_uid"]]["alive"]
        ]
        if not occupied_rooms:
            self.running = False
            socketio.emit(
                "match_over",
                {"winner": "monster", "reason": "تم القضاء على جميع القطط!"},
                room=self.match_id,
            )
            return

        if self.monster["target_room"] not in occupied_rooms:
            self.monster["target_room"] = random.choice(occupied_rooms)

        target_rid = self.monster["target_room"]
        target_x = 120 + (target_rid % 6) * 140
        target_y = 120 if target_rid < (self.rooms_count // 2) else 460

        dx = target_x - self.monster["x"]
        dy = target_y - self.monster["y"]
        dist = (dx ** 2 + dy ** 2) ** 0.5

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
            d_to_monster = ((rx - self.monster["x"]) ** 2 + (ry - self.monster["y"]) ** 2) ** 0.5
            if d_to_monster <= 220:
                for t_lvl in room["turrets"]:
                    self.monster["hp"] -= 18 * (2 ** (t_lvl - 1))

        if self.monster["hp"] <= 0:
            self.running = False
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            for uid, p in self.players.items():
                if p["alive"]:
                    c.execute(
                        """UPDATE users
                           SET gems = gems + 100,
                               xp = xp + 50,
                               level = level + (CASE WHEN xp + 50 >= level * 100 THEN 1 ELSE 0 END)
                           WHERE game_uid=?""",
                        (uid,),
                    )
            conn.commit()
            conn.close()
            socketio.emit(
                "match_over",
                {"winner": "cats", "reason": "تم القضاء على صياد الأحلام! (+100 جوهرة)"},
                room=self.match_id,
            )
            return

        socketio.emit(
            "state_update",
            {
                "players": self.players,
                "rooms": self.dorm_rooms,
                "monster": self.monster,
            },
            room=self.match_id,
        )


def _game_loop_worker():
    while True:
        time.sleep(0.5)
        for mid in list(active_matches.keys()):
            m = active_matches.get(mid)
            if m and m.running:
                m.tick()
            elif mid in active_matches:
                del active_matches[mid]
      
