"""
capture_proximity.py - HIL Capture to Proximity Oracle Database

Runs a LabWired co-simulation for the ultrasonic distance sensor and
materializes the results into proximity.db.
"""

import sqlite3
import numpy as np
import labwired
import time
import mmap
import struct
import os
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "proximity.db"
CONFIG_PATH = Path(__file__).parent / "proximity_twin_config.yaml"
SHM_PATH = "/tmp/labwired_proximity_imu"
FIRMWARE_PATH = "/home/blueaz/Python/Evaluation/labwired-core/tests/fixtures/stm32f401-blinky.elf"

def capture_session(samples=100, description="HIL Recovery Simulation"):
    print(f"[*] Starting Proximity Capture Session...")
    
    # 1. Initialize Shared Memory
    if os.path.exists(SHM_PATH): os.remove(SHM_PATH)
    with open(SHM_PATH, "wb+") as f:
        f.write(b'\x00' * 128)
        f.flush()
    shm_fd = os.open(SHM_PATH, os.O_RDWR)
    shm = mmap.mmap(shm_fd, 128)

    # 2. Setup Database Session
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    
    date_str = time.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("INSERT INTO sessions (date, description, target_flex_depth_mm) VALUES (?, ?, ?)",
                   (date_str, description, 150))
    session_id = cursor.lastrowid
    print(f"[*] Initialized Session ID: {session_id}")

    # 3. Initialize Machine
    machine = labwired.Machine(FIRMWARE_PATH, str(CONFIG_PATH))
    
    # 4. Generate Movement Data (Mock flexion)
    t = np.linspace(0, 2*np.pi, samples)
    distances = 200 + 100 * np.cos(t) # mm range 100-300
    
    # 5. Capture Loop
    CYCLES_PER_SAMPLE = 840_000 # 100Hz
    captured_count = 0
    
    for i, dist_mm in enumerate(distances):
        dist_val = int(dist_mm)
        timestamp = i * 10 # 10ms intervals
        
        # Write to virtual hardware (I2C 0x24)
        shm[0x00] = 0x02 # Data Ready
        shm[0x01:0x03] = struct.pack(">H", dist_val)
        
        # Advance MCU
        machine.step(CYCLES_PER_SAMPLE)
        
        # Grounding: Save to DB
        cursor.execute("INSERT INTO readings (session_id, timestamp_ms, distance_mm) VALUES (?, ?, ?)",
                       (session_id, timestamp, dist_val))
        captured_count += 1
        
        if i % 25 == 0:
            print(f"  [Capture] t={timestamp}ms | dist={dist_val}mm")

    conn.commit()
    conn.close()
    
    shm.close()
    os.close(shm_fd)
    
    print("\n" + "="*50)
    print("PROXIMITY CAPTURE COMPLETE")
    print("="*50)
    print(f"Database:      {DB_PATH}")
    print(f"Session ID:    {session_id}")
    print(f"Samples:       {captured_count}")
    print("="*50)

if __name__ == "__main__":
    capture_session()
