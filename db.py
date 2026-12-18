from datetime import datetime, timedelta, timezone
import secrets
import psycopg2
from psycopg2.extras import RealDictCursor
from config import DATABASE_URL, PRIMARY_ADMIN


def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def init_db():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT,
                    lang TEXT DEFAULT 'ar',
                    points INT DEFAULT 0,
                    referrer_id BIGINT,
                    created_at TIMESTAMP DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS point_logs (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    delta INT NOT NULL,
                    reason TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS bans (
                    user_id BIGINT PRIMARY KEY,
                    ban_type TEXT NOT NULL,
                    reason TEXT,
                    expires_at TIMESTAMP,
                    ban_count INT DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS admins (
                    username TEXT PRIMARY KEY,
                    added_by TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS task_channels (
                    id SERIAL PRIMARY KEY,
                    url TEXT UNIQUE NOT NULL
                );
                CREATE TABLE IF NOT EXISTS claimed_tasks (
                    user_id BIGINT NOT NULL,
                    channel_url TEXT NOT NULL,
                    PRIMARY KEY (user_id, channel_url)
                );
                CREATE TABLE IF NOT EXISTS wheel_spins (
                    user_id BIGINT PRIMARY KEY,
                    last_spin TIMESTAMP NOT NULL
                );
                CREATE TABLE IF NOT EXISTS method3_locks (
                    user_id BIGINT NOT NULL,
                    slot_num INT NOT NULL,
                    locked_until TIMESTAMP NOT NULL,
                    PRIMARY KEY (user_id, slot_num)
                );
                CREATE TABLE IF NOT EXISTS method3_codes (
                    code TEXT PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    slot_num INT NOT NULL,
                    used BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS shop_orders (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    username TEXT,
                    offer_key TEXT NOT NULL,
                    cost INT NOT NULL,
                    link_id TEXT NOT NULL,
                    server_name TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT NOW()
                );
            """)


def ensure_user(user_id: int, username: str | None, referrer_id: int | None = None):
    uname = (username or "").lstrip("@").lower()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id, referrer_id FROM users WHERE user_id = %s", (user_id,))
            row = cur.fetchone()
            if not row:
                ref = referrer_id if (referrer_id and referrer_id != user_id) else None
                cur.execute(
                    "INSERT INTO users (user_id, username, referrer_id) VALUES (%s, %s, %s)",
                    (user_id, uname, ref),
                )
                return True, ref
            if uname:
                cur.execute("UPDATE users SET username = %s WHERE user_id = %s", (uname, user_id))
            return False, row["referrer_id"]


def get_user(user_id: int):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE user_id = %s", (user_id,))
            return cur.fetchone()


def get_users_count() -> int:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM users")
            return cur.fetchone()["c"]


def get_all_user_ids() -> list[int]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users")
            return [r["user_id"] for r in cur.fetchall()]


def set_user_lang(user_id: int, lang: str):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE users SET lang = %s WHERE user_id = %s", (lang, user_id))


def add_points(user_id: int, delta: int, reason: str = ""):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE users SET points = points + %s WHERE user_id = %s", (delta, user_id))
            cur.execute(
                "INSERT INTO point_logs (user_id, delta, reason) VALUES (%s, %s, %s)",
                (user_id, delta, reason),
            )


def get_points_stats(user_id: int):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(SUM(delta),0) AS s FROM point_logs WHERE user_id=%s AND delta>0 AND created_at>=%s",
                (user_id, day_ago),
            )
            day_pts = cur.fetchone()["s"]
            cur.execute(
                "SELECT COALESCE(SUM(delta),0) AS s FROM point_logs WHERE user_id=%s AND delta>0 AND created_at>=%s",
                (user_id, week_ago),
            )
            week_pts = cur.fetchone()["s"]
            cur.execute(
                "SELECT COALESCE(SUM(delta),0) AS s FROM point_logs WHERE user_id=%s AND delta>0 AND created_at>=%s",
                (user_id, month_ago),
            )
            month_pts = cur.fetchone()["s"]
            cur.execute("SELECT COUNT(*) AS c FROM users WHERE referrer_id = %s", (user_id,))
            refs = cur.fetchone()["c"]
    return day_pts, week_pts, month_pts, refs
def is_admin(username: str | None) -> bool:
    u = (username or "").lstrip("@").lower()
    if not u:
        return False
    if u == PRIMARY_ADMIN:
        return True
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM admins WHERE username = %s", (u,))
            return cur.fetchone() is not None


def add_admin(username: str, added_by: str):
    u = username.lstrip("@").lower()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO admins (username, added_by) VALUES (%s, %s) ON CONFLICT (username) DO NOTHING",
                (u, added_by),
            )


def remove_admin(username: str) -> bool:
    u = username.lstrip("@").lower()
    if u == PRIMARY_ADMIN:
        return False
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM admins WHERE username = %s", (u,))
            return cur.rowcount > 0


def get_task_channels() -> list[str]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT url FROM task_channels ORDER BY id ASC")
            return [r["url"] for r in cur.fetchall()]


def add_task_channel(url: str) -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO task_channels (url) VALUES (%s) ON CONFLICT (url) DO NOTHING RETURNING id",
                (url.strip(),),
            )
            return cur.fetchone() is not None


def remove_task_channel(url: str) -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM task_channels WHERE url = %s", (url.strip(),))
            return cur.rowcount > 0


def get_ban_info(user_id: int):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM bans WHERE user_id = %s", (user_id,))
            row = cur.fetchone()
            if not row:
                return {"active": False, "ban_type": "none", "remaining": None, "ban_count": 0, "reason": ""}
            active = False
            remaining = None
            if row["ban_type"] == "perm":
                active = True
            elif row["ban_type"] in ("temp", "week", "month") and row["expires_at"]:
                if row["expires_at"] > now:
                    active = True
                    remaining = row["expires_at"] - now
            return {
                "active": active,
                "ban_type": row["ban_type"],
                "remaining": remaining,
                "ban_count": row["ban_count"],
                "reason": row["reason"] or "اكتشف نظام البوت أنشطة غير طبيعية",
            }


def set_ban(user_id: int, ban_type: str, reason: str = "اكتشف نظام البوت أنشطة غير طبيعية"):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expires = None
    if ban_type == "week":
        expires = now + timedelta(days=7)
    elif ban_type == "month":
        expires = now + timedelta(days=30)
    elif ban_type == "temp":
        expires = now + timedelta(days=1)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO bans (user_id, ban_type, reason, expires_at, ban_count, updated_at)
                VALUES (%s, %s, %s, %s, 1, %s)
                ON CONFLICT (user_id) DO UPDATE SET
                    ban_type = EXCLUDED.ban_type,
                    reason = EXCLUDED.reason,
                    expires_at = EXCLUDED.expires_at,
                    ban_count = bans.ban_count + 1,
                    updated_at = EXCLUDED.updated_at
                """,
                (user_id, ban_type, reason, expires, now),
            )


def unban_user(user_id: int):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE bans SET ban_type = 'none', expires_at = NULL WHERE user_id = %s",
                (user_id,),
            )


def issue_method3_code(user_id: int, slot_num: int) -> str:
    code = f"ON-{secrets.token_hex(3).upper()}"
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO method3_codes (code, user_id, slot_num, used) VALUES (%s, %s, %s, FALSE)",
                (code, user_id, slot_num),
            )
    return code


def redeem_method3_code(user_id: int, code: str):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM method3_codes WHERE code = %s AND user_id = %s AND used = FALSE",
                (code.strip().upper(), user_id),
            )
            row = cur.fetchone()
            if not row:
                return None
            cur.execute("UPDATE method3_codes SET used = TRUE WHERE code = %s", (row["code"],))
            lock_until = now + timedelta(hours=24)
            cur.execute(
                """
                INSERT INTO method3_locks (user_id, slot_num, locked_until)
                VALUES (%s, %s, %s)
                ON CONFLICT (user_id, slot_num) DO UPDATE SET locked_until = EXCLUDED.locked_until
                """,
                (user_id, row["slot_num"], lock_until),
            )
            return row["slot_num"]


def get_slot_lock(user_id: int, slot_num: int):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT locked_until FROM method3_locks WHERE user_id = %s AND slot_num = %s",
                (user_id, slot_num),
            )
            row = cur.fetchone()
            if row and row["locked_until"] > now:
                return row["locked_until"] - now
            return None
          
