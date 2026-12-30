import secrets
import sqlite3
import string
from datetime import datetime, timezone


class Database:
    def __init__(self, path: str):
        self.path = path

    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    async def init(self):
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL DEFAULT '',
                referral_code TEXT UNIQUE,
                referrer_id INTEGER,
                joined_channel INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                joined_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_users_referrer ON users(referrer_id);
            """)

    def ensure_user(self, user_id: int, name: str = ""):
        with self.connect() as c:
            c.execute(
                "INSERT INTO users(user_id,name,created_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET name=excluded.name",
                (user_id, name or "", datetime.now(timezone.utc).isoformat())
            )

    def get_or_create_code(self, user_id: int) -> str:
        with self.connect() as c:
            row = c.execute("SELECT referral_code FROM users WHERE user_id=?", (user_id,)).fetchone()
            if row and row["referral_code"]:
                return row["referral_code"]
            alphabet = string.ascii_uppercase + string.digits
            while True:
                code = "R" + "".join(secrets.choice(alphabet) for _ in range(8))
                exists = c.execute("SELECT 1 FROM users WHERE referral_code=?", (code,)).fetchone()
                if not exists:
                    break
            c.execute("UPDATE users SET referral_code=? WHERE user_id=?", (code, user_id))
            return code

    def user_id_for_code(self, code: str):
        with self.connect() as c:
            row = c.execute("SELECT user_id FROM users WHERE referral_code=?", (code,)).fetchone()
            return int(row["user_id"]) if row else None

    def set_referral(self, invitee_id: int, referrer_id: int):
        with self.connect() as c:
            # First valid referral wins; self-referrals are rejected by caller.
            c.execute(
                "UPDATE users SET referrer_id=? WHERE user_id=? AND referrer_id IS NULL",
                (referrer_id, invitee_id)
            )

    def mark_joined(self, user_id: int):
        with self.connect() as c:
            c.execute(
                "UPDATE users SET joined_channel=1, joined_at=? "
                "WHERE user_id=? AND referrer_id IS NOT NULL AND joined_channel=0",
                (datetime.now(timezone.utc).isoformat(), user_id)
            )

    def get_stats(self, user_id: int):
        with self.connect() as c:
            invited = c.execute("SELECT COUNT(*) n FROM users WHERE referrer_id=?", (user_id,)).fetchone()["n"]
            joined = c.execute(
                "SELECT COUNT(*) n FROM users WHERE referrer_id=? AND joined_channel=1", (user_id,)
            ).fetchone()["n"]
            return {"invited": invited, "joined": joined, "pending": invited - joined}

    def leaderboard(self, limit=10):
        with self.connect() as c:
            rows = c.execute("""
                SELECT u.name,
                       COUNT(r.user_id) AS invited,
                       SUM(CASE WHEN r.joined_channel=1 THEN 1 ELSE 0 END) AS joined
                FROM users u
                JOIN users r ON r.referrer_id=u.user_id
                GROUP BY u.user_id
                ORDER BY joined DESC, invited DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [(r["name"] or str(r["user_id"]), r["invited"], r["joined"] or 0) for r in rows]

    def global_stats(self):
        with self.connect() as c:
            users = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
            referrals = c.execute("SELECT COUNT(*) n FROM users WHERE referrer_id IS NOT NULL").fetchone()["n"]
            joined = c.execute("SELECT COUNT(*) n FROM users WHERE referrer_id IS NOT NULL AND joined_channel=1").fetchone()["n"]
            return users, referrals, joined

    def export_rows(self):
        with self.connect() as c:
            rows = c.execute("""
                SELECT user_id,name,referral_code,referrer_id,joined_channel,created_at
                FROM users ORDER BY created_at
            """).fetchall()
            return [tuple(r) for r in rows]
