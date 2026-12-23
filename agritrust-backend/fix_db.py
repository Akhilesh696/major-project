"""Idempotent database repair utility — delegates safely to database.init_db()."""
from database import get_connection, init_db

if __name__ == "__main__":
    init_db()
    conn = get_connection()
    try:
        fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
        print("PRAGMA foreign_key_check:", fk_issues)
    finally:
        conn.close()
    print("Done")
