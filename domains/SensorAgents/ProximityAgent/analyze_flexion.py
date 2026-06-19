"""
analyze_flexion.py - Proximity Oracle Baseline Analysis

Analyzes a captured proximity session to identify flexion depth, 
min/max values, and repetitive movement (rep count).
"""

import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "proximity.db"

def analyze_session(session_id=1):
    print(f"[*] Analyzing Proximity Session ID: {session_id}")
    
    conn = sqlite3.connect(str(DB_PATH))
    df = pd.read_sql(f"SELECT distance_mm FROM readings WHERE session_id = {session_id} ORDER BY timestamp_ms", conn)
    
    if df.empty:
        print("[!] No readings found.")
        conn.close()
        return

    distances = df['distance_mm'].values
    
    # 1. Basic Metrics
    max_flex = int(np.max(distances)) # Further distance (extension)
    min_flex = int(np.min(distances)) # Closest distance (flexion)
    mean_flex = np.mean(distances)
    
    # 2. Rep Count (Heuristic: detect local minima)
    # Distance decreases as you flex knee. Minima = peak flexion.
    # Simple rep detection based on crossing the mean threshold
    centered = distances - mean_flex
    crossings = np.where(np.diff(np.sign(centered)))[0]
    rep_count = len(crossings) // 2
    
    # 3. Status Assessment
    # If min_flex is below target (150mm), mark as SUCCESS
    cursor = conn.cursor()
    cursor.execute("SELECT target_flex_depth_mm FROM sessions WHERE id = ?", (session_id,))
    target = cursor.fetchone()[0]
    
    status = "SUCCESS" if min_flex <= target else "NEEDS_IMPROVEMENT"
    
    # 4. Save to DB
    cursor.execute('''
    INSERT INTO flexion_analysis (session_id, max_flex_mm, min_flex_mm, rep_count, status)
    VALUES (?, ?, ?, ?, ?)
    ''', (session_id, max_flex, min_flex, rep_count, status))
    
    conn.commit()
    conn.close()
    
    print("\n" + "="*50)
    print("FLEXION ANALYSIS SUMMARY")
    print("="*50)
    print(f"Max Extension:  {max_flex}mm")
    print(f"Max Flexion:    {min_flex}mm (Target: {target}mm)")
    print(f"Estimated Reps: {rep_count}")
    print(f"Final Status:   {status}")
    print("="*50)

if __name__ == "__main__":
    analyze_session()
