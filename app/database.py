import sqlite3
import os

def get_db_connection():
    """Establishes a connection to the SQLite database."""
    db_path = os.path.join('data', 't90_videos.db')
    
    # Ensure the data directory exists
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def setup_database():
    """Creates the necessary database tables if they don't already exist."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Video table with processing status
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS videos (
        video_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        upload_date TEXT,
        category TEXT,
        ocr_status TEXT NOT NULL DEFAULT 'PENDING',
        processed_at TIMESTAMP
    )
    ''')

    # Players table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_name TEXT NOT NULL UNIQUE
    )
    ''')

    # Playlists table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS playlists (
        playlist_id TEXT PRIMARY KEY,
        playlist_title TEXT NOT NULL
    )
    ''')

    # Linking table for videos and players (many-to-many)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS video_players (
        video_id TEXT,
        player_id INTEGER,
        PRIMARY KEY (video_id, player_id),
        FOREIGN KEY (video_id) REFERENCES videos (video_id),
        FOREIGN KEY (player_id) REFERENCES players (player_id)
    )
    ''')

    # Linking table for videos and playlists (many-to-many)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS video_playlists (
        video_id TEXT,
        playlist_id TEXT,
        PRIMARY KEY (video_id, playlist_id),
        FOREIGN KEY (video_id) REFERENCES videos (video_id),
        FOREIGN KEY (playlist_id) REFERENCES playlists (playlist_id)
    )
    ''')

    conn.commit()
    conn.close()
    print("Database setup complete. Tables are ready.")

