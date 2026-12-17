import sqlite3
from datetime import datetime

DB_PATH = "business.db"

DEFAULT_SLOTS = [
    "10:00 AM",
    "11:30 AM",
    "02:00 PM",
    "04:00 PM",
]


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # CRM Leads Table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            phone TEXT PRIMARY KEY,
            name TEXT,
            interest TEXT,
            status TEXT DEFAULT 'New Lead',
            updated_at TEXT
        )
    """)

    # Calendar Bookings Table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT,
            customer_name TEXT,
            date TEXT,
            time_slot TEXT,
            topic TEXT,
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()


def get_or_create_lead(phone: str) -> dict:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT * FROM leads WHERE phone = ?", (phone,))
    row = cur.fetchone()

    if row:
        lead = dict(row)
    else:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur.execute(
            "INSERT INTO leads (phone, name, interest, status, updated_at) VALUES (?, ?, ?, ?, ?)",
            (phone, "Unknown Prospect", "General Inquiry", "New Lead", now),
        )
        conn.commit()
        lead = {
            "phone": phone,
            "name": "Unknown Prospect",
            "interest": "General Inquiry",
            "status": "New Lead",
            "updated_at": now,
        }

    conn.close()
    return lead


def update_lead(phone: str, name: str = None, interest: str = None, status: str = None) -> dict:
    lead = get_or_create_lead(phone)
    new_name = name if name else lead["name"]
    new_interest = interest if interest else lead["interest"]
    new_status = status if status else lead["status"]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE leads
        SET name = ?, interest = ?, status = ?, updated_at = ?
        WHERE phone = ?
        """,
        (new_name, new_interest, new_status, now, phone),
    )
    conn.commit()
    conn.close()
    return get_or_create_lead(phone)


def get_available_slots(date: str) -> list[str]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT time_slot FROM meetings WHERE date = ?", (date,))
    booked = {row[0] for row in cur.fetchall()}
    conn.close()
    return [slot for slot in DEFAULT_SLOTS if slot not in booked]


def book_meeting(phone: str, customer_name: str, date: str, time_slot: str, topic: str) -> dict:
    available = get_available_slots(date)
    if time_slot not in available:
        return {"success": False, "error": f"Slot {time_slot} on {date} is no longer available."}

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO meetings (phone, customer_name, date, time_slot, topic, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (phone, customer_name, date, time_slot, topic, now),
    )
    conn.commit()
    conn.close()

    # Automatically update CRM status when meeting is booked
    update_lead(phone=phone, name=customer_name, interest=topic, status="Meeting Scheduled")
    return {"success": True, "date": date, "time_slot": time_slot, "topic": topic}


def get_all_crm_data() -> dict:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT * FROM leads ORDER BY updated_at DESC")
    leads = [dict(r) for r in cur.fetchall()]

    cur.execute("SELECT * FROM meetings ORDER BY id DESC")
    meetings = [dict(r) for r in cur.fetchall()]

    conn.close()
    return {"leads": leads, "meetings": meetings}