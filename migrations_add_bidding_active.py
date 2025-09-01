import sqlite3

def migrate():
    conn = sqlite3.connect('login.db')
    cursor = conn.cursor()

    # Add bidding_active column to properties table, default 0 (False)
    cursor.execute("ALTER TABLE properties ADD COLUMN bidding_active INTEGER DEFAULT 0")

    conn.commit()
    conn.close()
    print("Migration complete: Added 'bidding_active' column to properties table.")

if __name__ == "__main__":
    migrate()
