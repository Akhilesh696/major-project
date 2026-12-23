"""
Development & Demo Seed Script (Non-Production Only).
Creates idempotent demo accounts, sample locations, and a sample transporter profile
for the 10-15 minute project presentation without altering real AGMARKNET market data.
"""
import os
import sys
from datetime import datetime, timezone

import bcrypt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database import get_connection, init_db


DEMO_USERS = [
    ("Ramesh Gowda (Demo Farmer)", "demo.farmer@agritrust.com", "DemoFarmer@123", "farmer", "Kolar, Karnataka"),
    ("Ananya Fresh Mart (Demo Buyer)", "demo.buyer@agritrust.com", "DemoBuyer@123", "buyer", "Bengaluru, Karnataka"),
    ("Suresh Logistics (Demo Transporter)", "demo.transporter@agritrust.com", "DemoTransporter@123", "transporter", "Bengaluru Rural, Karnataka"),
    ("Quality Inspector (Demo)", "demo.inspector@agritrust.com", "DemoInspector@123", "inspector", "Bengaluru, Karnataka"),
    ("Platform Admin (Demo)", "demo.admin@agritrust.com", "DemoAdmin@123", "admin", "Bengaluru, Karnataka"),
]

DEMO_LOCATIONS = {
    "demo.farmer@agritrust.com": ("farmer", "Kolar Farm", "Kolar APMC Yard, Karnataka 563101", 13.1367, 78.1291),
    "demo.buyer@agritrust.com": ("buyer", "Bengaluru Mart", "Yeshwanthpur Market, Bengaluru 560022", 13.0285, 77.5409),
}


def seed_demo_data():
    init_db()
    conn = get_connection()
    now_iso = datetime.now(timezone.utc).isoformat()
    created_users = 0
    try:
        user_ids = {}
        for name, email, password, role, location in DEMO_USERS:
            row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if row:
                user_ids[email] = row["id"]
                continue
            pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            cur = conn.execute(
                """
                INSERT INTO users (name, email, password_hash, role, location, status, createdAt)
                VALUES (?, ?, ?, ?, ?, 'active', ?)
                """,
                (name, email, pw_hash, role, location, now_iso),
            )
            user_ids[email] = cur.lastrowid
            created_users += 1

        for email, (role_type, label, addr, lat, lng) in DEMO_LOCATIONS.items():
            uid = user_ids.get(email)
            if not uid:
                continue
            exists = conn.execute("SELECT id FROM user_locations WHERE userId = ?", (uid,)).fetchone()
            if not exists:
                conn.execute(
                    """
                    INSERT INTO user_locations (userId, roleType, label, address, latitude, longitude, isDefault, confirmed, createdAt, updatedAt)
                    VALUES (?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
                    """,
                    (uid, role_type, label, addr, lat, lng, now_iso, now_iso),
                )

        t_uid = user_ids.get("demo.transporter@agritrust.com")
        if t_uid:
            t_exists = conn.execute("SELECT id FROM transporters WHERE userId = ?", (t_uid,)).fetchone()
            if not t_exists:
                conn.execute(
                    """
                    INSERT INTO transporters (userId, vehicleType, vehicleNumber, availability, createdAt, updatedAt)
                    VALUES (?, 'mini_truck', 'KA-01-AG-2026', 'available', ?, ?)
                    """,
                    (t_uid, now_iso, now_iso),
                )

        conn.commit()
        return {"status": "ok", "newDemoUsersCreated": created_users, "totalDemoAccounts": len(DEMO_USERS)}
    finally:
        conn.close()


if __name__ == "__main__":
    result = seed_demo_data()
    print(result)
