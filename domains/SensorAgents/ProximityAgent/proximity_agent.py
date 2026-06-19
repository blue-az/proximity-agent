"""
proximity_agent.py - Proximity Expert System

Unblinds the "Flex Depth" modality by reading from the Virtual I2C Bridge (0x24).
Provides analytical insights into spatial proximity during high-G movements.
"""

import json
import os
import mmap
import struct

SHM_PATH = "/tmp/labwired_proximity_bridge"

def get_proximity_status():
    if not os.path.exists(SHM_PATH):
        return {"status": "OFFLINE", "error": "Bridge not initialized"}
        
    shm_fd = os.open(SHM_PATH, os.O_RDONLY)
    shm = mmap.mmap(shm_fd, 128, access=mmap.ACCESS_READ)
    
    # Read from I2C Register 0x24
    try:
        raw_val = shm[0x24:0x26]
        distance_cm = struct.unpack(">H", raw_val)[0]
    except Exception as e:
        return {"status": "ERROR", "error": str(e)}
    finally:
        shm.close()
        os.close(shm_fd)
        
    return {
        "status": "OPERATIONAL",
        "flex_depth_cm": distance_cm,
        "modality": "Ultrasonic-to-I2C (0x24)"
    }

def analyze_proximity_log():
    log_path = "/home/blueaz/Python/project-phoenix/domains/SensorAgents/ProximityAgent/proximity_sim_log.json"
    if not os.path.exists(log_path):
        return None
        
    with open(log_path, 'r') as f:
        data = json.load(f)
        
    avg_dist = sum(d['flex_depth_cm'] for d in data) / len(data)
    min_dist = min(d['flex_depth_cm'] for d in data)
    max_dist = max(d['flex_depth_cm'] for d in data)
    
    return {
        "average_flex_depth": round(avg_dist, 2),
        "minimum_flex_depth": round(min_dist, 2),
        "maximum_flex_depth": round(max_dist, 2),
        "sample_count": len(data)
    }

if __name__ == "__main__":
    status = get_proximity_status()
    print(f"[*] Proximity Status: {status['status']}")
    if status['status'] == "OPERATIONAL":
        print(f"  Current Flex Depth: {status['flex_depth_cm']} cm")
        
    analysis = analyze_proximity_log()
    if analysis:
        print(f"[*] Performance Summary:")
        print(f"  Avg Flex Depth: {analysis['average_flex_depth']} cm")
        print(f"  Min Flex Depth: {analysis['minimum_flex_depth']} cm (Impact Zone)")
        print(f"  Max Flex Depth: {analysis['maximum_flex_depth']} cm")
