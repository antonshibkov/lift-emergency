import os
from datetime import datetime, timedelta

DATABASE_URL = os.environ.get("DATABASE_URL")
USE_PG = DATABASE_URL is not None

if USE_PG:
    import psycopg2
    import psycopg2.extras
else:
    import sqlite3

COLORS = [
    "bg-blue-500", "bg-green-500", "bg-orange-500", "bg-purple-500",
    "bg-red-500", "bg-teal-500", "bg-pink-500", "bg-indigo-500",
    "bg-yellow-500", "bg-cyan-500", "bg-rose-500", "bg-emerald-500"
]


def get_db():
    if USE_PG:
        conn = psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
        conn.autocommit = False
        return conn
    else:
        conn = sqlite3.connect("emergency_shifts.db")
        conn.row_factory = sqlite3.Row
        return conn


def _q(sql):
    if USE_PG:
        return sql.replace("?", "%s")
    return sql


def _fetchone(cursor):
    return cursor.fetchone()


def _fetchall(cursor):
    return cursor.fetchall()


def _rowcount(cursor):
    return cursor.rowcount


def init_db():
    conn = get_db()
    cur = conn.cursor()

    if USE_PG:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'mechanic',
                pin_code TEXT NOT NULL DEFAULT '0000',
                color TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS shifts (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                handover_time TEXT NOT NULL DEFAULT '8:00',
                handover_status TEXT NOT NULL DEFAULT 'confirmed',
                approved_by INTEGER,
                UNIQUE(user_id, date)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS handover_notes (
                id SERIAL PRIMARY KEY,
                date TEXT NOT NULL,
                from_user_id INTEGER NOT NULL REFERENCES users(id),
                to_user_id INTEGER NOT NULL REFERENCES users(id),
                notes TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'mechanic',
                pin_code TEXT NOT NULL DEFAULT '0000',
                color TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                handover_time TEXT NOT NULL DEFAULT '8:00',
                handover_status TEXT NOT NULL DEFAULT 'confirmed',
                approved_by INTEGER,
                UNIQUE(user_id, date),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS handover_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                from_user_id INTEGER NOT NULL,
                to_user_id INTEGER NOT NULL,
                notes TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (from_user_id) REFERENCES users(id),
                FOREIGN KEY (to_user_id) REFERENCES users(id)
            )
        """)

    cur.execute("SELECT COUNT(*) as cnt FROM users")
    if cur.fetchone()["cnt"] == 0:
        test_users = [
            ("Антон Шипков", "+79001234567", "mechanic", "1111", "bg-blue-500"),
            ("Андрей", "+79007654321", "mechanic", "2222", "bg-green-500"),
            ("Главный Инженер", "+79000000000", "engineer", "0000", ""),
        ]
        for u in test_users:
            cur.execute(_q("INSERT INTO users (name, phone, role, pin_code, color) VALUES (?, ?, ?, ?, ?)"), u)

    cur.execute("SELECT id FROM users WHERE name = 'Главный Инженер' AND role = 'engineer'")
    if not cur.fetchone():
        cur.execute(_q("INSERT INTO users (name, phone, role, pin_code, color, is_active) VALUES (?, ?, ?, ?, ?, ?)"),
                    ('Главный Инженер', '+79000000000', 'engineer', '0000', 'bg-slate-500', 1))
    else:
        cur.execute(_q("UPDATE users SET is_active = 1, pin_code = '0000' WHERE name = 'Главный Инженер' AND role = 'engineer'"))

    if not USE_PG:
        cur.execute("PRAGMA table_info(users)")
        columns = [col[1] for col in cur.fetchall()]
        if "pin_code" not in columns:
            cur.execute("ALTER TABLE users ADD COLUMN pin_code TEXT NOT NULL DEFAULT '0000'")
        if "is_active" not in columns:
            cur.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
        if "color" not in columns:
            cur.execute("ALTER TABLE users ADD COLUMN color TEXT NOT NULL DEFAULT ''")

        cur.execute("PRAGMA table_info(shifts)")
        shift_columns = [col[1] for col in cur.fetchall()]
        if "status" not in shift_columns:
            cur.execute("ALTER TABLE shifts ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'")
        if "approved_by" not in shift_columns:
            cur.execute("ALTER TABLE shifts ADD COLUMN approved_by INTEGER")
        if "handover_time" not in shift_columns:
            cur.execute("ALTER TABLE shifts ADD COLUMN handover_time TEXT NOT NULL DEFAULT '8:00'")
        if "handover_status" not in shift_columns:
            cur.execute("ALTER TABLE shifts ADD COLUMN handover_status TEXT NOT NULL DEFAULT 'confirmed'")

    conn.commit()
    conn.close()


def authenticate(user_id, pin_code):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("SELECT id, name, phone, role, pin_code, color FROM users WHERE id = ? AND is_active = 1"), (user_id,))
    row = _fetchone(cur)
    conn.close()
    if row and row["pin_code"] == pin_code:
        return {"id": row["id"], "name": row["name"], "phone": row["phone"], "role": row["role"], "color": row["color"]}
    return None


def get_calendar(year, month):
    conn = get_db()
    cur = conn.cursor()
    prefix = f"{year}-{month:02d}-"
    cur.execute(_q("""
        SELECT s.id, s.date, s.status, u.id as user_id, u.name, u.color
        FROM shifts s JOIN users u ON s.user_id = u.id
        WHERE s.date LIKE ? AND u.is_active = 1
        ORDER BY s.date
    """), (prefix + "%",))
    rows = _fetchall(cur)
    conn.close()
    return [dict(row) for row in rows]


def get_today_duty():
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    current_hour = now.hour
    conn = get_db()
    cur = conn.cursor()

    if current_hour >= 8:
        cur.execute(_q("""
            SELECT s.id as shift_id, u.id, u.name, u.phone, u.color, s.handover_time, s.handover_status
            FROM shifts s JOIN users u ON s.user_id = u.id
            WHERE s.date = ? AND u.is_active = 1
            ORDER BY s.handover_time ASC
            LIMIT 1
        """), (today,))
    else:
        yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        cur.execute(_q("""
            SELECT s.id as shift_id, u.id, u.name, u.phone, u.color, s.handover_time, s.handover_status
            FROM shifts s JOIN users u ON s.user_id = u.id
            WHERE s.date = ? AND u.is_active = 1
            ORDER BY s.handover_time DESC
            LIMIT 1
        """), (yesterday,))

    row = _fetchone(cur)
    conn.close()
    if row:
        return {"shift_id": row["shift_id"], "id": row["id"], "name": row["name"], "phone": row["phone"],
                "color": row["color"], "handover_time": row["handover_time"],
                "handover_status": row["handover_status"]}
    return None


def get_upcoming_shifts(limit=5):
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("""
        SELECT s.date, u.name, u.phone, u.color
        FROM shifts s JOIN users u ON s.user_id = u.id
        WHERE s.date > ? AND u.is_active = 1
        ORDER BY s.date ASC
        LIMIT ?
    """), (today, limit))
    rows = _fetchall(cur)
    conn.close()
    return [dict(row) for row in rows]


def book_shifts(user_id, dates):
    conn = get_db()
    cur = conn.cursor()
    if USE_PG:
        for d in dates:
            cur.execute(_q("INSERT INTO shifts (user_id, date, status) VALUES (?, ?, 'pending') ON CONFLICT DO NOTHING"), (user_id, d))
    else:
        cur.executemany(
            "INSERT OR IGNORE INTO shifts (user_id, date, status) VALUES (?, ?, 'pending')",
            [(user_id, d) for d in dates]
        )
    conn.commit()
    conn.close()


def assign_shift(user_id, date):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("DELETE FROM shifts WHERE date = ?"), (date,))
    cur.execute(_q("INSERT INTO shifts (user_id, date, status) VALUES (?, ?, 'pending')"), (user_id, date))
    conn.commit()
    conn.close()


def remove_shift_by_date(date):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("DELETE FROM shifts WHERE date = ?"), (date,))
    conn.commit()
    conn.close()


def clear_user_month(user_id, year, month):
    conn = get_db()
    cur = conn.cursor()
    prefix = f"{year}-{month:02d}-"
    cur.execute(_q("DELETE FROM shifts WHERE user_id = ? AND date LIKE ? AND status = 'pending'"), (user_id, prefix + "%"))
    conn.commit()
    conn.close()


def approve_month(year, month, engineer_id):
    conn = get_db()
    cur = conn.cursor()
    prefix = f"{year}-{month:02d}-"
    cur.execute(_q("UPDATE shifts SET status = 'approved', approved_by = ? WHERE date LIKE ? AND status = 'pending'"), (engineer_id, prefix + "%"))
    conn.commit()
    conn.close()


def unapprove_month(year, month):
    conn = get_db()
    cur = conn.cursor()
    prefix = f"{year}-{month:02d}-"
    if USE_PG:
        cur.execute(_q("UPDATE shifts SET status = 'pending', approved_by = NULL WHERE date LIKE ? AND status = 'approved'"), (prefix + "%",))
    else:
        cur.execute(_q("UPDATE shifts SET status = 'pending', approved_by = NULL WHERE date LIKE ? AND status = 'approved'"), (prefix + "%",))
    conn.commit()
    conn.close()


def get_month_status(year, month):
    conn = get_db()
    cur = conn.cursor()
    prefix = f"{year}-{month:02d}-"
    cur.execute(_q("SELECT status FROM shifts WHERE date LIKE ? LIMIT 1"), (prefix + "%",))
    row = _fetchone(cur)
    conn.close()
    if row:
        return row["status"]
    return None


def get_all_users():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, name, phone, role, pin_code, color, is_active FROM users WHERE is_active = 1 ORDER BY role DESC, name")
    rows = _fetchall(cur)
    conn.close()
    return [dict(row) for row in rows]


def get_inactive_users():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, name, phone, role, pin_code, color, is_active FROM users WHERE is_active = 0 ORDER BY name")
    rows = _fetchall(cur)
    conn.close()
    return [dict(row) for row in rows]


def add_user(name, phone, pin_code, role="mechanic", color=""):
    conn = get_db()
    cur = conn.cursor()
    if not color and role == "mechanic":
        cur.execute("SELECT color FROM users WHERE role = 'mechanic' AND is_active = 1")
        used = {row["color"] for row in _fetchall(cur)}
        for c in COLORS:
            if c not in used:
                color = c
                break
    cur.execute(_q("INSERT INTO users (name, phone, role, pin_code, color) VALUES (?, ?, ?, ?, ?)"), (name, phone, role, pin_code, color))
    conn.commit()
    conn.close()


def delete_shift(shift_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("DELETE FROM shifts WHERE id = ? AND status = 'pending'"), (shift_id,))
    conn.commit()
    conn.close()


def update_user(user_id, name=None, phone=None, pin_code=None, role=None, color=None):
    conn = get_db()
    cur = conn.cursor()
    fields = []
    values = []
    if name is not None:
        fields.append("name = ?")
        values.append(name)
    if phone is not None:
        fields.append("phone = ?")
        values.append(phone)
    if pin_code is not None:
        fields.append("pin_code = ?")
        values.append(pin_code)
    if role is not None:
        fields.append("role = ?")
        values.append(role)
    if color is not None:
        fields.append("color = ?")
        values.append(color)
    if fields:
        values.append(user_id)
        cur.execute(_q(f"UPDATE users SET {', '.join(fields)} WHERE id = ?"), values)
        conn.commit()
    conn.close()


def cancel_my_shift(user_id, date):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("""
        DELETE FROM shifts
        WHERE user_id = ? AND date = ? AND status = 'pending'
    """), (user_id, date))
    deleted = _rowcount(cur)
    conn.commit()
    conn.close()
    return deleted > 0


def delete_user(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("UPDATE users SET is_active = 0 WHERE id = ?"), (user_id,))
    conn.commit()
    conn.close()


def restore_user(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("UPDATE users SET is_active = 1 WHERE id = ?"), (user_id,))
    conn.commit()
    conn.close()


def get_users_with_shifts(year, month):
    conn = get_db()
    cur = conn.cursor()
    prefix = f"{year}-{month:02d}-"
    cur.execute(_q("""
        SELECT DISTINCT u.id, u.name, u.color
        FROM shifts s JOIN users u ON s.user_id = u.id
        WHERE s.date LIKE ? AND u.is_active = 1
    """), (prefix + "%",))
    rows = _fetchall(cur)
    conn.close()
    return [dict(row) for row in rows]


def get_shifts_count(year, month):
    conn = get_db()
    cur = conn.cursor()
    prefix = f"{year}-{month:02d}-"
    cur.execute(_q("""
        SELECT u.id, u.name, COUNT(s.id) as shift_count
        FROM users u
        LEFT JOIN shifts s ON s.user_id = u.id AND s.date LIKE ?
        WHERE u.is_active = 1 AND u.role = 'mechanic'
        GROUP BY u.id
    """), (prefix + "%",))
    rows = _fetchall(cur)
    conn.close()
    return [dict(row) for row in rows]


def submit_handover(date, from_user_id, to_user_id, notes, handover_time='8:00'):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q(
        "INSERT INTO handover_notes (date, from_user_id, to_user_id, notes) VALUES (?, ?, ?, ?)"
    ), (date, from_user_id, to_user_id, notes))
    cur.execute(_q(
        "UPDATE shifts SET handover_time = ?, handover_status = 'pending' WHERE user_id = ? AND date = ?"
    ), (handover_time, from_user_id, date))
    conn.commit()
    conn.close()


def confirm_handover_time(shift_id, handover_time, handover_status='confirmed'):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q(
        "UPDATE shifts SET handover_time = ?, handover_status = ? WHERE id = ?"
    ), (handover_time, handover_status, shift_id))
    conn.commit()
    conn.close()


def get_current_handover(to_user_id):
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_db()
    cur = conn.cursor()
    cur.execute(_q("""
        SELECT hn.id, hn.notes, hn.created_at, u.name as from_name
        FROM handover_notes hn
        JOIN users u ON hn.from_user_id = u.id
        WHERE hn.to_user_id = ? AND hn.date = ?
        ORDER BY hn.created_at DESC
        LIMIT 1
    """), (to_user_id, today))
    row = _fetchone(cur)
    conn.close()
    return dict(row) if row else None


def get_handover_confirmation(to_user_id=None):
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_db()
    cur = conn.cursor()
    if to_user_id:
        cur.execute(_q("""
            SELECT s.handover_time, s.handover_status, u.name as to_name
            FROM shifts s
            JOIN users u ON s.user_id = u.id
            WHERE s.date = ? AND s.handover_status IN ('confirmed', 'pending') AND s.user_id = ?
            LIMIT 1
        """), (today, to_user_id))
    else:
        cur.execute(_q("""
            SELECT s.handover_time, s.handover_status, u.name as to_name
            FROM shifts s
            JOIN users u ON s.user_id = u.id
            WHERE s.date = ? AND s.handover_status IN ('confirmed', 'pending')
            LIMIT 1
        """), (today,))
    row = _fetchone(cur)
    conn.close()
    return dict(row) if row else None
