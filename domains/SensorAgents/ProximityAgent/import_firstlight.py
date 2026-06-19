import sqlite3
import os
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "proximity.db"
LOG_PATH = Path(__file__).parent / "data" / "firstlight_success_log.txt"

def import_log():
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    
    # 1. Create a session with full provenance
    provenance_desc = "Physical Capture: PROX-BENCH-003 First Light; Source: HC-SR04 on nRF52840; Timestamp: 2026-05-26; Script: firstlight_success_log.txt direct import; Chain: Hardware -> Serial -> firstlight_success_log.txt -> proximity.db"
    
    cursor.execute("INSERT INTO sessions (date, description, target_flex_depth_mm) VALUES (datetime('now'), ?, ?)", 
                   (provenance_desc, 0))
    session_id = cursor.lastrowid
    print(f"Created session {session_id} with provenance.")
    
    # 2. Insert readings
    count = 0
    with open(LOG_PATH, 'r') as f:
        for line in f:
            parts = line.strip().split(',')
            if len(parts) >= 3:
                ts_ms = int(parts[0])
                # pulse_us = int(parts[1])
                dist_mm = int(parts[2])
                cursor.execute("INSERT INTO readings (session_id, timestamp_ms, distance_mm) VALUES (?, ?, ?)",
                               (session_id, ts_ms, dist_mm))
                count += 1
                
    conn.commit()
    conn.close()
    print(f"Imported {count} readings.")
    return session_id

if __name__ == "__main__":
    import_log()
