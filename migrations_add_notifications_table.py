import sqlite3

def upgrade():
    conn = sqlite3.connect('login.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    ''')
    conn.commit()
    conn.close()

def downgrade():
    conn = sqlite3.connect('login.db')
    c = conn.cursor()
    c.execute('DROP TABLE IF EXISTS notifications')
    conn.commit()
    conn.close()

if __name__ == '__main__':
    upgrade()
