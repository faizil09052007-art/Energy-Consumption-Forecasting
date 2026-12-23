import os
import sqlite3
from datetime import datetime

DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "energy_app.db")

def get_connection(db_path=None):
    if db_path is None:
        db_path = DEFAULT_DB_PATH
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(db_path=None):
    conn = get_connection(db_path)
    cursor = conn.cursor()
    
    # Table: live_energy_history (Stores real current-date user entries)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS live_energy_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            college_id TEXT NOT NULL,
            date TEXT NOT NULL,
            energy_kwh REAL NOT NULL,
            source TEXT DEFAULT 'manual',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(college_id, date)
        );
    """)
    
    # Table: prediction_logs (Internal developer log for predictions)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS prediction_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            college_id TEXT NOT NULL,
            input_date TEXT NOT NULL,
            input_kwh REAL NOT NULL,
            tomorrow_prediction REAL NOT NULL,
            weekly_total REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    
    conn.commit()
    conn.close()

def upsert_live_energy(college_id, date_str, energy_kwh, source='manual', db_path=None):
    conn = get_connection(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO live_energy_history (college_id, date, energy_kwh, source, created_at, updated_at)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        ON CONFLICT(college_id, date) DO UPDATE SET
            energy_kwh = excluded.energy_kwh,
            source = excluded.source,
            updated_at = CURRENT_TIMESTAMP;
    """, (college_id, date_str, float(energy_kwh), source))
    
    conn.commit()
    conn.close()

def get_live_energy_history(college_id, limit=None, db_path=None):
    conn = get_connection(db_path)
    cursor = conn.cursor()
    
    query = """
        SELECT date, energy_kwh, source, updated_at FROM live_energy_history
        WHERE college_id = ?
        ORDER BY date ASC
    """
    if limit is not None:
        query += f" LIMIT {int(limit)}"
        
    cursor.execute(query, (college_id,))
    rows = cursor.fetchall()
    conn.close()
    
    return [{'date': row['date'], 'energy_kwh': row['energy_kwh'], 'source': row['source']} for row in rows]

def get_live_entry_for_date(college_id, date_str, db_path=None):
    conn = get_connection(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT date, energy_kwh, source FROM live_energy_history
        WHERE college_id = ? AND date = ?
    """, (college_id, date_str))
    
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {'date': row['date'], 'energy_kwh': row['energy_kwh'], 'source': row['source']}
    return None

def log_prediction(college_id, input_date, input_kwh, tomorrow_prediction, weekly_total, db_path=None):
    conn = get_connection(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO prediction_logs (college_id, input_date, input_kwh, tomorrow_prediction, weekly_total, created_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    """, (college_id, input_date, float(input_kwh), float(tomorrow_prediction), float(weekly_total)))
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Live energy database schema initialized successfully.")
