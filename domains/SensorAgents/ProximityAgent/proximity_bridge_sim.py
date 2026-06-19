"""
proximity_bridge_sim.py - Virtual Ultrasonic-to-I2C Bridge

Fuses 3D trajectory data with a simulated ultrasonic sensor.
Calculates "Flex Depth" (distance to Z=0 ground plane) and exposes it 
at I2C address 0x24 (Shared Memory).
"""

import json
import os
import mmap
import struct
import time
import numpy as np

# Path to the substrate (Swing 399 from GolfAgent)
SUBSTRATE_PATH = "/home/blueaz/Python/project-phoenix/domains/SensorAgents/GolfAgent/swing_399_path.json"
SHM_PATH = "/tmp/labwired_proximity_bridge"

def run_bridge_simulation():
    # 1. Load Substrate
    if not os.path.exists(SUBSTRATE_PATH):
        print(f"Error: Substrate not found at {SUBSTRATE_PATH}")
        return
        
    with open(SUBSTRATE_PATH, 'r') as f:
        path_data = json.load(f)
        
    print(f"[*] Loaded {len(path_data)} frames from substrate.")

    # 2. Initialize Shared Memory (Virtual Bridge)
    # Address 0x24 (36) is our target.
    print(f"[*] Initializing Virtual I2C Bridge (0x24) at {SHM_PATH}")
    if os.path.exists(SHM_PATH): os.remove(SHM_PATH)
    with open(SHM_PATH, "wb+") as f:
        f.write(b'\x00' * 128)
        f.flush()
    shm_fd = os.open(SHM_PATH, os.O_RDWR)
    shm = mmap.mmap(shm_fd, 128)

    # 3. Simulation Loop
    print("[*] Starting Bridge Loop...")
    flex_depth_log = []
    
    for i, frame in enumerate(path_data):
        # Calculate Flex Depth: Absolute distance from ground (Z-plane)
        # We'll treat the coordinates as mm, so / 10 for cm.
        z_coord = frame['z']
        distance_cm = abs(z_coord) / 10.0
        
        # Scale for 16-bit register
        dist_scaled = int(np.clip(distance_cm, 0, 65535))
        
        # Write to I2C Register 0x24 (Big Endian)
        shm[0x24:0x26] = struct.pack(">H", dist_scaled)
        
        # Record for agent verification
        flex_depth_log.append({
            'frame': i,
            'flex_depth_cm': round(distance_cm, 2)
        })
        
        if i % 50 == 0:
            print(f"  [Frame {i:3d}] Flex Depth: {distance_cm:.2f} cm | I2C 0x24 Updated")
            
    # Save simulation log
    output_path = "proximity_sim_log.json"
    with open(output_path, "w") as f:
        json.dump(flex_depth_log, f, indent=2)
    print(f"[*] Simulation complete. Log saved to {output_path}")

    shm.close()
    os.close(shm_fd)

if __name__ == "__main__":
    run_bridge_simulation()
