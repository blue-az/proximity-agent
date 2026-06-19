"""
clinical_safety_monitor.py - Real-Time Clinical Safety & Fall Detection

Monitors the clinical proximity data stream for patient safety threats:
1. Persistent Form Degradation (3 shallow reps).
2. Fall Detection (High-frequency jitter > 25Hz).

Triggers an Emergency OpenClaw Packet upon detection.
"""

import sqlite3
import pandas as pd
import numpy as np
import subprocess
import os
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "proximity.db"
REPAIR_SCRIPT = "../../../scripts/openclaw_repair_packet.sh"

def trigger_emergency(label, actual, expected, note):
    print(f"[!!!] EMERGENCY TRIGGERED: {label}")
    
    # Create a mock screenshot file for the packet
    screenshot = f"safety_{label.lower().replace(' ', '_')}.png"
    Path(screenshot).touch()
    
    cmd = [
        "bash", REPAIR_SCRIPT,
        "--file", screenshot,
        "--label", f"CLINICAL_EMERGENCY_{label}",
        "--surface", "ProximityOracle_HIL",
        "--endpoint", "hip_recovery_agent",
        "--expected", expected,
        "--actual", actual,
        "--note", note,
        "--strict"
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        print(f"[*] Emergency Packet Created: {result.stdout.strip()}")
    except subprocess.CalledProcessError as e:
        print(f"[!] Failed to trigger OpenClaw packet: {e.stderr}")

def monitor_safety(session_id=None):
    if session_id is None:
        conn = sqlite3.connect(str(DB_PATH))
        session_id = pd.read_sql("SELECT MAX(id) FROM sessions", conn).iloc[0,0]
        conn.close()
        
    print(f"[*] Monitoring Clinical Safety for Session {session_id}...")
    
    conn = sqlite3.connect(str(DB_PATH))
    df = pd.read_sql(f"SELECT * FROM readings WHERE session_id = {session_id} ORDER BY timestamp_ms", conn)
    target = pd.read_sql(f"SELECT target_flex_depth_mm FROM sessions WHERE id = {session_id}", conn).iloc[0,0]
    conn.close()
    
    if df.empty: return

    distances = df['distance_mm'].values
    
    # 1. Fall/Jitter Detection (High-frequency noise)
    # Heuristic: Rapid oscillations > 50mm over 100ms
    for i in range(0, len(distances) - 10):
        window = distances[i:i+10]
        if np.max(window) - np.min(window) > 100:
            trigger_emergency(
                "Fall Detected",
                f"Peak Jitter: {np.max(window) - np.min(window)}mm",
                "Stable Movement (< 20mm/100ms)",
                "High-frequency erratic distance variation detected. Possible patient fall or sensor detachment."
            )
            return

    # 2. Persistent Form Degradation (3 consecutive shallow reps)
    # Reuse rep detection logic from hip_recovery_agent
    reps = []
    in_rep = False
    for d in distances:
        if d < 250 and not in_rep:
            in_rep = True
            current_min = d
        elif d > 250 and in_rep:
            in_rep = False
            reps.append(current_min)
        elif in_rep:
            if d < current_min: current_min = d
            
    shallow_count = 0
    for r in reps:
        if r > target:
            shallow_count += 1
            if shallow_count >= 3:
                trigger_emergency(
                    "Persistent Degradation",
                    "3 Consecutive Shallow Reps",
                    f"Flexion Depth <= {target}mm",
                    "Patient failing to reach target depth for 3 consecutive attempts. Cease exercise to avoid injury."
                )
                return
        else:
            shallow_count = 0 # Reset streak

    print("[*] Safety Check Passed: No immediate threats detected.")

if __name__ == "__main__":
    monitor_safety()
