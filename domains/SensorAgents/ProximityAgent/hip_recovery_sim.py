"""
hip_recovery_sim.py - Clinical Proximity Simulation Engine

Generates realistic shoulder-to-knee distance data for hip recovery exercises.
Simulates success, fatigue, the 'wall test' anomaly, and 'zero' triggers.

Register Map (0x24):
  0x00: STATUS (bit 1 = Data Ready)
  0x01: DIST_H (High byte, mm)
  0x02: DIST_L (Low byte, mm)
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

def generate_hip_recovery_data():
    """
    Simulates a medical exercise set:
    - 3 Good Reps (Down to 100mm)
    - 1 Wall Test Anomaly (Static 300mm -> 50mm -> Static 300mm)
    - 2 Fatigue Reps (Down to 180mm, target was 150mm)
    - 1 Peak Flexion 'Zero' Trigger (Measurement drops to 0mm at peak)
    """
    # Timebase: 10 seconds at 100Hz (1000 samples)
    t = np.linspace(0, 10, 1000)
    dist = np.full(1000, 300.0) # Resting standing distance: 300mm
    
    # 1. 3 Good Reps (Samples 0-450)
    for i in range(3):
        start = i * 150
        segment = np.linspace(0, np.pi, 150)
        dist[start:start+150] = 300 - 200 * np.sin(segment) # Dips to 100mm
        
    # 2. Wall Test Anomaly (Samples 450-600)
    # Fast approach to a surface, static hold, then retreat
    dist[450:475] = np.linspace(300, 50, 25)
    dist[475:575] = 50.0 # Static near a wall
    dist[575:600] = np.linspace(50, 300, 25)
    
    # 3. 2 Fatigue Reps (Samples 600-900)
    for i in range(2):
        start = 600 + i * 150
        segment = np.linspace(0, np.pi, 150)
        dist[start:start+150] = 300 - 120 * np.sin(segment) # Dips only to 180mm
        
    # 4. Zero Trigger (Samples 900-1000)
    start = 900
    segment = np.linspace(0, np.pi, 100)
    flex_rep = 300 - 300 * np.sin(segment)
    # Force the peak to zero
    flex_rep[45:55] = 0.0
    dist[start:start+100] = flex_rep
    
    return dist

def run_clinical_hil(description="Clinical Assessment Set"):
    print(f"[*] Initializing Clinical HIL Simulation...")
    
    # Setup HIL
    if os.path.exists(SHM_PATH): os.remove(SHM_PATH)
    with open(SHM_PATH, "wb+") as f:
        f.write(b'\x00' * 128)
        f.flush()
    shm_fd = os.open(SHM_PATH, os.O_RDWR)
    shm = mmap.mmap(shm_fd, 128)
    machine = labwired.Machine(FIRMWARE_PATH, str(CONFIG_PATH))
    
    # Setup DB
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    date_str = time.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("INSERT INTO sessions (date, description, target_flex_depth_mm) VALUES (?, ?, ?)",
                   (date_str, description, 150))
    session_id = cursor.lastrowid
    
    # Data Generation
    distances = generate_hip_recovery_data()
    
    print(f"[*] Starting Cycle-Locked Injection (100Hz)...")
    CYCLES_PER_SAMPLE = 840_000
    
    for i, dist_mm in enumerate(distances):
        dist_val = int(dist_mm)
        timestamp = i * 10
        
        # Write to I2C Bridge (0x24)
        shm[0x00] = 0x02
        shm[0x01:0x03] = struct.pack(">H", dist_val)
        
        # Advance Virtual MCU
        machine.step(CYCLES_PER_SAMPLE)
        
        # Ground to DB
        cursor.execute("INSERT INTO readings (session_id, timestamp_ms, distance_mm) VALUES (?, ?, ?)",
                       (session_id, timestamp, dist_val))
        
        if i % 100 == 0:
            print(f"  [Time {i/100:.1f}s] Dist: {dist_val:3d}mm")

    conn.commit()
    conn.close()
    shm.close()
    os.close(shm_fd)
    
    print("\n" + "="*50)
    print("CLINICAL HIL SESSION COMPLETE")
    print("="*50)
    print(f"Session ID: {session_id}")
    print(f"Target:     150mm")
    print(f"Scenarios:  Success, Wall Test, Fatigue, Zero-Triggers")
    print("="*50)

if __name__ == "__main__":
    run_clinical_hil()
