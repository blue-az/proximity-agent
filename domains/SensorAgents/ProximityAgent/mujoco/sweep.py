"""Scripted body-motion sweep for Phoenix proximity feasibility.

Drives a torso-thigh-shin kinematic chain through a lift/lower trajectory,
measures the distance between the named shoulder and knee sites at each
sample, and writes a CSV shaped for ProximityAgent ingestion.
"""

from __future__ import annotations

import csv
from pathlib import Path

import mujoco
import numpy as np

MODEL_PATH = Path(__file__).parent / "model.xml"
OUTPUT_CSV = Path(__file__).parents[4] / "docs/domain_runs/PROX-MUJOCO-001/shoulder_knee.csv"

DT = 0.02
LIFT_DURATION = 1.0
LOWER_DURATION = 1.0
HIP_MAX_DEG = 90.0


def _site_id(model: mujoco.MjModel, name: str) -> int:
    sid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, name)
    if sid < 0:
        raise ValueError(f"site {name!r} not found in model")
    return sid


def _joint_qposadr(model: mujoco.MjModel, name: str) -> int:
    jid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)
    if jid < 0:
        raise ValueError(f"joint {name!r} not found in model")
    return int(model.jnt_qposadr[jid])


def _site_distance_mm(data: mujoco.MjData, site_a: int, site_b: int) -> float:
    return float(np.linalg.norm(data.site_xpos[site_a] - data.site_xpos[site_b]) * 1000.0)


def _trajectory():
    """Yield (time_s, phase, hip_rad) samples."""
    n_lift = int(round(LIFT_DURATION / DT)) + 1
    for i in range(n_lift):
        s = i / (n_lift - 1)
        yield i * DT, "lift", np.deg2rad(HIP_MAX_DEG) * s

    t0 = LIFT_DURATION + DT
    n_lower = int(round(LOWER_DURATION / DT)) + 1
    for i in range(n_lower):
        s = i / (n_lower - 1)
        yield t0 + i * DT, "lower", np.deg2rad(HIP_MAX_DEG) * (1.0 - s)


def run() -> list[tuple[float, str, float]]:
    model = mujoco.MjModel.from_xml_path(str(MODEL_PATH))
    data = mujoco.MjData(model)

    shoulder_sid = _site_id(model, "shoulder")
    knee_sid = _site_id(model, "knee")
    hip_qadr = _joint_qposadr(model, "hip")
    knee_qadr = _joint_qposadr(model, "knee")

    rows: list[tuple[float, str, float]] = []
    for t, phase, hip_rad in _trajectory():
        data.qpos[hip_qadr] = hip_rad
        data.qpos[knee_qadr] = 0.0
        mujoco.mj_forward(model, data)
        rows.append((t, phase, _site_distance_mm(data, shoulder_sid, knee_sid)))

    with OUTPUT_CSV.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "phase", "shoulder_knee_mm"])
        for t, phase, d in rows:
            w.writerow([f"{t:.4f}", phase, f"{d:.3f}"])

    return rows


if __name__ == "__main__":
    rows = run()
    print(f"wrote {len(rows)} samples -> {OUTPUT_CSV}")
    print(f"  first: t={rows[0][0]:.3f}s phase={rows[0][1]} dist={rows[0][2]:.2f}mm")
    print(f"  mid:   t={rows[len(rows)//2][0]:.3f}s phase={rows[len(rows)//2][1]} dist={rows[len(rows)//2][2]:.2f}mm")
    print(f"  last:  t={rows[-1][0]:.3f}s phase={rows[-1][1]} dist={rows[-1][2]:.2f}mm")
