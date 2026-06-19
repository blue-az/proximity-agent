"""
hip_recovery_agent.py - Clinical Assessment Expert System

Analyzes captured hip recovery sessions. 
Implements:
- Rep counting with threshold validation.
- False positive detection (The 'Wall Test').
- Form degradation analysis (Fatigue detection).
- 'Zero' trigger validation.
"""

import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "proximity.db"

def analyze_clinical_session(session_id=None):
    if session_id is None:
        # Get latest session
        conn = sqlite3.connect(str(DB_PATH))
        session_id = pd.read_sql("SELECT MAX(id) FROM sessions", conn).iloc[0,0]
        conn.close()
        
    print(f"[*] Analyzing Clinical Session ID: {session_id}")
    
    conn = sqlite3.connect(str(DB_PATH))
    df = pd.read_sql(f"SELECT * FROM readings WHERE session_id = {session_id} ORDER BY timestamp_ms", conn)
    target = pd.read_sql(f"SELECT target_flex_depth_mm FROM sessions WHERE id = {session_id}", conn).iloc[0,0]
    
    if df.empty:
        print("[!] No data found.")
        conn.close()
        return

    distances = df['distance_mm'].values
    
    # 1. 'Zero' Trigger Validation
    # original prototype saw measurements 'go to zero' during positive detection.
    zero_count = np.sum(distances == 0)
    print(f"[*] Valid Zero Triggers Detected: {zero_count}")
    
    # 2. Wall Test Anomaly Detection
    # Logic: If distance remains static (< 5mm variance) at a low value (> 1s), it's a wall, not a rep.
    is_wall = False
    for i in range(0, len(distances) - 100):
        window = distances[i:i+100]
        if np.max(window) - np.min(window) < 5 and np.mean(window) < 100:
            is_wall = True
            print(f"[!] WARNING: Wall Test Anomaly Detected at t={i*10}ms (Static low distance).")
            break

    # 3. Rep Counting & Form Analysis
    # Heuristic: Find local minima below target threshold.
    # Exclude segments flagged as 'Wall'.
    reps = []
    in_rep = False
    
    # Filter out static wall segments for rep counting
    filtered_distances = np.copy(distances)
    if is_wall:
        # Simple mask: if static, set to high value to avoid rep trigger
        for i in range(0, len(distances) - 100):
            window = distances[i:i+100]
            if np.max(window) - np.min(window) < 2 and np.mean(window) < 100:
                filtered_distances[i:i+100] = 300
    
    # Basic rep detection logic
    for i in range(1, len(filtered_distances) - 1):
        # Rep trigger: Dips below threshold
        if filtered_distances[i] < 250 and not in_rep:
            in_rep = True
            current_min = filtered_distances[i]
        elif filtered_distances[i] > 250 and in_rep:
            in_rep = False
            reps.append(current_min)
        elif in_rep:
            if filtered_distances[i] < current_min:
                current_min = filtered_distances[i]
                
    valid_reps = [r for r in reps if r <= target]
    shallow_reps = [r for r in reps if r > target]
    
    # 4. Form Degradation (Fatigue)
    degradation = 0
    if len(valid_reps) >= 2:
        # Check trend of first 2 vs last 2 valid reps
        degradation = ((np.mean(valid_reps[-2:]) - np.mean(valid_reps[:2])) / np.mean(valid_reps[:2])) * 100

    # 5. Summary Report
    print("\n" + "="*50)
    print("CLINICAL ASSESSMENT REPORT")
    print("="*50)
    print(f"Total Repetitions Attempted: {len(reps)}")
    print(f"Valid Reps (Target {target}mm): {len(valid_reps)}")
    print(f"Shallow Reps (Fatigue):     {len(shallow_reps)}")
    print(f"Form Degradation:            {degradation:.1f}%")
    print(f"Zero-Value Triggers:         {zero_count}")
    
    verdict = "ADHERENCE OK"
    if is_wall: verdict = "INVALID (Wall Detected)"
    elif degradation > 10: verdict = "WARNING: Fatigue Detected"
    elif len(valid_reps) < 3: verdict = "INCOMPLETE"
    
    print(f"FINAL CLINICAL VERDICT:      {verdict}")
    print("="*50)
    
    # Save result to DB
    cursor = conn.cursor()
    cursor.execute('''
    INSERT INTO flexion_analysis (session_id, max_flex_mm, min_flex_mm, rep_count, status)
    VALUES (?, ?, ?, ?, ?)
    ''', (int(session_id), int(np.max(distances)), int(np.min(distances)), int(len(valid_reps)), str(verdict)))
    conn.commit()
    conn.close()

if __name__ == "__main__":
    analyze_clinical_session()
