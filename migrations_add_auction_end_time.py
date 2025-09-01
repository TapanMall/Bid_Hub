import sqlite3

def migrate():
    conn = sqlite3.connect('login.db')
    cursor = conn.cursor()

    # Add auction_end_time column to properties table
    try:
        cursor.execute("ALTER TABLE properties ADD COLUMN auction_end_time TEXT")
        print("Migration complete: Added 'auction_end_time' column to properties table.")
    except sqlite3.OperationalError:
        print("Column 'auction_end_time' already exists in properties table.")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    migrate()
