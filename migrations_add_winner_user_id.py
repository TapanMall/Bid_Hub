import sqlite3

def upgrade():
    conn = sqlite3.connect('login.db')
    c = conn.cursor()
    # Add winner_user_id column to properties table
    c.execute("ALTER TABLE properties ADD COLUMN winner_user_id INTEGER")
    conn.commit()
    conn.close()

def downgrade():
    # SQLite does not support dropping columns easily, so this is a no-op or requires table recreation
    pass

if __name__ == '__main__':
    upgrade()
