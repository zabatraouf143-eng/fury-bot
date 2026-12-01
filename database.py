import random
import hashlib
import sqlite3

DB_PATH = "game_online.db"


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


def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def generate_uid() -> str:
    return str(random.randint(10000000, 99999999))


def get_user_dict(conn: sqlite3.Connection, uid: str):
    c = conn.cursor()
    c.execute(
        """SELECT game_uid, email, nickname, level, gems, skin, owned_skins, owned_emotes
           FROM users WHERE game_uid=?""",
        (uid,),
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
    ]
    return dict(zip(fields, row))
  
