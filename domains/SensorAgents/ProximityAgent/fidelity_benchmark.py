"""
fidelity_benchmark.py - High-Fidelity vs. Low-Fidelity Comparison

Simulates a 10Hz mobile app sensor by downsampling our 100Hz grounded data.
Demonstrates the 'Detection Gap' where lower fidelity sensors miss peak 
flexion events (Zero Triggers).
"""

import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "proximity.db"

def run_fidelity_benchmark(session_id=2):
    print(f"[*] Starting 'Sovereign' Fidelity Comparison (Session {session_id})...")
    
    conn = sqlite3.connect(str(DB_PATH))
    df = pd.read_sql(f"SELECT timestamp_ms, distance_mm FROM readings WHERE session_id = {session_id} ORDER BY timestamp_ms", conn)
    conn.close()
    
    if df.empty:
        print("[!] No data found for session.")
        return

    # 1. Ground Truth (100Hz / 10ms sampling)
    gt_timestamps = df['timestamp_ms'].values
    gt_distances = df['distance_mm'].values
    
    # 2. Simulated Low-Fidelity (10Hz / 100ms sampling)
    # We take every 10th sample
    lf_indices = np.arange(0, len(gt_timestamps), 10)
    lf_timestamps = gt_timestamps[lf_indices]
    lf_distances = gt_distances[lf_indices]
    
    # 3. Peak Detection Analysis (The Zero Trigger)
    gt_zero_indices = np.where(gt_distances == 0)[0]
    gt_zero_timestamps = gt_timestamps[gt_zero_indices]
    
    lf_zero_indices = np.where(lf_distances == 0)[0]
    lf_zero_timestamps = lf_timestamps[lf_zero_indices]
    
    print("\n" + "="*60)
    print("DETECTION GAP LOG: 'ZERO TRIGGER' CAPTURE")
    print("="*60)
    
    missed_count = 0
    for ts in gt_zero_timestamps:
        if ts not in lf_zero_timestamps:
            print(f"[!] MISSED: Ground Truth peak (0mm) at t={ts:4d}ms NOT captured by 10Hz model.")
            missed_count += 1
        else:
            print(f"[*] CAPTURED: Ground Truth peak (0mm) at t={ts:4d}ms registered by 10Hz model.")
            
    # 4. Magnitude Discrepancy
    gt_min = np.min(gt_distances)
    lf_min = np.min(lf_distances)
    
    print("\n" + "="*60)
    print("FIDELITY BENCHMARK SUMMARY")
    print("="*60)
    print(f"Ground Truth Min (100Hz): {gt_min:4d}mm")
    print(f"Low-Fidelity Min (10Hz):  {lf_min:4d}mm")
    print(f"Peak Error:               {lf_min - gt_min:4d}mm")
    print(f"Total Zero Triggers Missed: {missed_count} / {len(gt_zero_timestamps)}")
    print("-" * 60)
    
    if missed_count > 0:
        print("[*] VERDICT: 10Hz mobile app fidelity is MATHEMATICALLY INSUFFICIENT.")
        print("    It fails to capture transient peak flexion events required for clinical safety.")
    else:
        print("[*] VERDICT: 10Hz sufficient (Unlikely for transient peaks).")
    print("="*60)
    
    # Save results to report file
    with open("FIDELITY_BENCHMARK_REPORT.md", "w") as f:
        f.write(f"# Fidelity Benchmark Report: 100Hz vs 10Hz\n\n")
        f.write(f"- **Session ID**: {session_id}\n")
        f.write(f"- **Missed Zero Triggers**: {missed_count}\n")
        f.write(f"- **Peak Magnitude Error**: {lf_min - gt_min}mm\n\n")
        f.write(f"## Evidence\n")
        if missed_count > 0:
            f.write(f"The 10Hz model failed to register clinical peak flexion (0mm) at {missed_count} distinct timestamps.\n")

if __name__ == "__main__":
    run_fidelity_benchmark()
