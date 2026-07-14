import sqlite3
import hashlib
import secrets
import datetime

# ----------------- DB Initialization -----------------
def init_auth_db():
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    
    # Create users table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    
    # Create user_threads mapping table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_threads (
            username TEXT NOT NULL,
            thread_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (username, thread_id)
        )
    """)
    conn.commit()
    conn.close()

# Initialize tables on import
init_auth_db()

# ----------------- Password Hashing -----------------
def hash_password(password: str) -> str:
    """Generate a random salt and securely hash the password using PBKDF2 with SHA-256."""
    salt = secrets.token_hex(16)
    pwdhash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 100000)
    return f"{salt}:{pwdhash.hex()}"

def verify_password(password: str, stored_password_hash: str) -> bool:
    """Verify password by checking its hash against the stored hash."""
    try:
        salt, pwdhash_hex = stored_password_hash.split(':')
        pwdhash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 100000)
        return pwdhash.hex() == pwdhash_hex
    except Exception:
        return False

# ----------------- User Authentication -----------------
def register_user(username: str, password: str) -> bool:
    """Register a new user. Returns True if successful, False if username already exists."""
    username = username.strip().lower()
    if not username or not password:
        return False
        
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    
    # Check if username exists
    cursor.execute("SELECT 1 FROM users WHERE username = ?", (username,))
    if cursor.fetchone():
        conn.close()
        return False
        
    # Save user with hashed password
    password_hash = hash_password(password)
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        cursor.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, password_hash, created_at)
        )
        conn.commit()
        success = True
    except Exception as e:
        print("Registration error:", e)
        success = False
    finally:
        conn.close()
    return success

def authenticate_user(username: str, password: str) -> bool:
    """Authenticate a user. Returns True if username and password match, False otherwise."""
    username = username.strip().lower()
    if not username or not password:
        return False
        
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    
    cursor.execute("SELECT password_hash FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return False
        
    return verify_password(password, row[0])

# ----------------- User Thread Scoping -----------------
def retrieve_user_threads(username: str) -> list[str]:
    """Retrieve all thread IDs associated with a specific user, sorted by creation date."""
    username = username.strip().lower()
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT thread_id FROM user_threads WHERE username = ? ORDER BY created_at ASC", (username,))
    threads = [row[0] for row in cursor.fetchall()]
    conn.close()
    return threads

def add_user_thread(username: str, thread_id: str):
    """Associate a new thread ID with a specific user."""
    username = username.strip().lower()
    thread_id = str(thread_id)
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        cursor.execute(
            "INSERT OR IGNORE INTO user_threads (username, thread_id, created_at) VALUES (?, ?, ?)",
            (username, thread_id, current_time)
        )
        conn.commit()
    except Exception as e:
        print("Error saving user thread:", e)
    finally:
        conn.close()
