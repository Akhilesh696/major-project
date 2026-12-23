"""
Seed script — creates all demo users for every role.
Safe to re-run: skips existing emails.

Run: python seed_users.py
"""
import sqlite3
import bcrypt
from datetime import datetime

DB_PATH = "agritrust.db"

DEMO_USERS = [
    # Farmers
    {"name": "Ravi Kumar",    "email": "ravi@farm.com",      "password": "password123", "role": "farmer",    "location": "Karnataka"},
    {"name": "Suresh Yadav",  "email": "suresh@farm.com",    "password": "password123", "role": "farmer",    "location": "Uttar Pradesh"},
    {"name": "Priya Patil",   "email": "priya@farm.com",     "password": "password123", "role": "farmer",    "location": "Maharashtra"},
    # Buyers
    {"name": "Arjun Mehta",   "email": "arjun@buyer.com",    "password": "password123", "role": "buyer",     "location": "Delhi"},
    {"name": "Sneha Reddy",   "email": "sneha@buyer.com",    "password": "password123", "role": "buyer",     "location": "Hyderabad"},
    # Inspector
    {"name": "Dr. Anjali Singh","email": "anjali@inspect.com","password": "password123","role": "inspector", "location": "Pune"},
    {"name": "Rahul Verma",   "email": "rahul@inspect.com",  "password": "password123", "role": "inspector", "location": "Chennai"},
    # Admin
    {"name": "Admin User",    "email": "admin@agritrust.com","password": "admin123",    "role": "admin",     "location": "Mumbai"},
]


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def seed():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    created = skipped = 0

    for user in DEMO_USERS:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (user["email"],)).fetchone()
        if existing:
            print(f"  SKIP  {user['email']}  (already exists)")
            skipped += 1
            continue

        password_hash = hash_password(user["password"])
        now = datetime.utcnow().isoformat()

        conn.execute(
            "INSERT INTO users (name, email, password_hash, role, location, status, createdAt) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user["name"], user["email"], password_hash, user["role"], user["location"], "active", now),
        )
        print(f"  OK    {user['email']}  ({user['role']})")
        created += 1

    conn.commit()
    conn.close()

    print(f"\n Done! Created: {created}  Skipped: {skipped}")
    print("\n Demo Credentials:")
    print("  Role        Email                    Password")
    print("  ----------  -----------------------  -----------")
    for u in DEMO_USERS:
        print(f"  {u['role']:<10}  {u['email']:<23}  {u['password']}")


if __name__ == "__main__":
    seed()
