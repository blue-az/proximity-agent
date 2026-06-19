
import sqlite3
import pandas as pd
import json
import os
from pathlib import Path
import sys

# Add cockpit_poc/agent path for report_builder
base_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(base_dir, "..", "..", ".."))
sys.path.append(os.path.join(project_root, "domains", "SensorAgents", "TennisAgent", "cockpit_poc", "agent"))
from core.report_builder import build_html_report

# Use absolute path for DB
base_dir = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(base_dir, "data", "proximity.db")

def generate_clinical_dashboard(session_id=None):
    if session_id is None:
        conn = sqlite3.connect(DB_PATH)
        session_id = pd.read_sql("SELECT MAX(id) FROM sessions", conn).iloc[0,0]
        conn.close()
        
    print(f"[*] Generating Clinical Dashboard for Session {session_id}...")
    
    conn = sqlite3.connect(DB_PATH)
    readings_df = pd.read_sql(f"SELECT timestamp_ms, distance_mm FROM readings WHERE session_id = {session_id} ORDER BY timestamp_ms", conn)
    analysis_df = pd.read_sql(f"SELECT * FROM flexion_analysis WHERE session_id = {session_id} ORDER BY id DESC LIMIT 1", conn)
    session_df = pd.read_sql(f"SELECT * FROM sessions WHERE id = {session_id}", conn)
    conn.close()
    
    if readings_df.empty:
        print(f"[!] readings_df empty for session {session_id}")
    if analysis_df.empty:
        print(f"[!] analysis_df empty for session {session_id}")
    if session_df.empty:
        print(f"[!] session_df empty for session {session_id}")
        
    if readings_df.empty or analysis_df.empty or session_df.empty:
        print("[!] Required data missing.")
        return

    analysis = analysis_df.iloc[0]
    session = session_df.iloc[0]
    
    # Calculate additional metrics for display
    distances = readings_df['distance_mm'].values
    zero_count = np.sum(distances == 0)
    
    sections_html = f"""
    <div class="summary">
        <h1>Proximity Oracle | Clinical Assessment</h1>
        <p style="color:#b7b7b7;">Session Date: {session['date']} | {session['description']}</p>
        
        <div style="display:grid; grid-template-columns: 1fr 1fr 1fr; gap:20px; margin-top:30px;">
            <div class="card" style="background:#1a1d23; padding:20px; border-radius:8px; border-left: 4px solid #f1c40f; text-align:center;">
                <div style="font-size:0.8em; color:#888;">VALID REPETITIONS</div>
                <div style="font-size:2.4em; font-weight:bold; color:#f1c40f;">{analysis['rep_count']}</div>
                <div style="font-size:0.8em; color:#b7b7b7; margin-top:5px;">Target: 150mm</div>
            </div>
            <div class="card" style="background:#1a1d23; padding:20px; border-radius:8px; border-left: 4px solid #48c9b0; text-align:center;">
                <div style="font-size:0.8em; color:#888;">ZERO TRIGGERS</div>
                <div style="font-size:2.4em; font-weight:bold; color:#48c9b0;">{zero_count}</div>
                <div style="font-size:0.8em; color:#b7b7b7; margin-top:5px;">Valid Peak Detections</div>
            </div>
            <div class="card" style="background:#1a1d23; padding:20px; border-radius:8px; border-left: 4px solid #E74C3C; text-align:center;">
                <div style="font-size:0.8em; color:#888;">CLINICAL STATUS</div>
                <div style="font-size:1.4em; font-weight:bold; color:#E74C3C; margin-top:10px;">{analysis['status']}</div>
                <div style="font-size:0.7em; color:#b7b7b7; margin-top:5px;">Check Verification Logs</div>
            </div>
        </div>

        <div style="margin-top:40px; background:#1a1d23; padding:20px; border-radius:8px;">
            <h3>🗺️ Shoulder-to-Knee Flexion Depth (100Hz)</h3>
            <p style="font-size:0.9em; color:#888;">Verification: Detecting "Zero" triggers and Wall Test anomalies.</p>
            <div id="flexion-plot" style="height:400px;"></div>
        </div>
        
        <div style="margin-top:20px; display:grid; grid-template-columns: repeat(3, 1fr); gap:15px;">
            <div class="card" style="background:#16191f; padding:15px; border-radius:8px; text-align:center;">
                <div style="font-size:0.8em; color:#888;">MAX EXTENSION</div>
                <div style="font-size:1.6em; font-weight:bold; color:#5dade2;">{analysis['max_flex_mm']}mm</div>
            </div>
            <div class="card" style="background:#16191f; padding:15px; border-radius:8px; text-align:center;">
                <div style="font-size:0.8em; color:#888;">PEAK FLEXION</div>
                <div style="font-size:1.6em; font-weight:bold; color:#48c9b0;">{analysis['min_flex_mm']}mm</div>
            </div>
            <div class="card" style="background:#16191f; padding:15px; border-radius:8px; text-align:center;">
                <div style="font-size:0.8em; color:#888;">HIL FIDELITY</div>
                <div style="font-size:1.6em; font-weight:bold; color:#f5b041;">CYCLE-LOCKED</div>
            </div>
        </div>
    </div>
    """
    
    scripts_html = f"""
    <script>
        const timestamps = {json.dumps((readings_df['timestamp_ms'] / 1000).tolist())};
        const distances = {json.dumps(readings_df['distance_mm'].tolist())};
        
        const trace = {{
            x: timestamps,
            y: distances,
            type: 'scatter',
            mode: 'lines',
            line: {{ color: '#f1c40f', width: 2 }},
            name: 'Distance (mm)'
        }};
        
        const target_line = {{
            type: 'line',
            x0: 0, x1: Math.max(...timestamps),
            y0: {session['target_flex_depth_mm']}, y1: {session['target_flex_depth_mm']},
            line: {{ color: '#E74C3C', width: 1, dash: 'dash' }},
            name: 'Target'
        }};
        
        const layout = {{
            paper_bgcolor: '#1a1d23',
            plot_bgcolor: '#1a1d23',
            font: {{ color: '#e6e6e6' }},
            xaxis: {{ title: 'Time (s)', gridcolor: '#333' }},
            yaxis: {{ title: 'Distance (mm)', gridcolor: '#333', range: [0, 350] }},
            margin: {{ l:50, r:20, b:50, t:20 }},
            shapes: [target_line]
        }};
        
        Plotly.newPlot('flexion-plot', [trace], layout);
    </script>
    """
    
    report_html = build_html_report(
        title="Project Phoenix | Clinical Assessment",
        sections_html=sections_html,
        scripts_html=scripts_html
    )
    
    output_path = "clinical_assessment_dashboard.html"
    with open(output_path, "w") as f:
        f.write(report_html)
    print(f"[*] Clinical Dashboard generated: {output_path}")

if __name__ == "__main__":
    import numpy as np # Needed for zero_count
    generate_clinical_dashboard()
