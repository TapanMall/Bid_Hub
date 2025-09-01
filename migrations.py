import sqlite3

DATABASE = 'login.db'

def migrate_properties_table():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()

    # Check if 'amenities' column exists
    cursor.execute("PRAGMA table_info(properties)")
    columns = [info[1] for info in cursor.fetchall()]
    if 'amenities' not in columns:
        cursor.execute("ALTER TABLE properties ADD COLUMN amenities TEXT")
        print("Added 'amenities' column to properties table.")

    # Check if 'contact_info' column exists
    if 'contact_info' not in columns:
        cursor.execute("ALTER TABLE properties ADD COLUMN contact_info TEXT")
        print("Added 'contact_info' column to properties table.")

    conn.commit()
    conn.close()

if __name__ == '__main__':
    migrate_properties_table()
