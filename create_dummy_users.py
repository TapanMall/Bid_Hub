import sqlite3
from werkzeug.security import generate_password_hash

def create_dummy_users():
    conn = sqlite3.connect('login.db')
    cursor = conn.cursor()

    users = [
        ('admin', 'admin@example.com', 'adminpass', 1),
        ('user1', 'user1@example.com', 'user1pass', 1),
        ('user2', 'user2@example.com', 'user2pass', 1),
    ]

    for username, email, password, is_approved in users:
        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        try:
            cursor.execute('INSERT INTO users (username, email, password, is_approved) VALUES (?, ?, ?, ?)',
                           (username, email, hashed_password, is_approved))
            print(f"User {username} created.")
        except sqlite3.IntegrityError:
            print(f"User {username} already exists.")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    create_dummy_users()
