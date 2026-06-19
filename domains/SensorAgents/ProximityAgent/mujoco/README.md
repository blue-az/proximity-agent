# MuJoCo Proximity Geometry Generator

## Overview
This directory contains a MuJoCo-based body kinematics model used to generate synthetic ground truth for the **Proximity Oracle**.

MuJoCo serves as a **body-geometry generator** upstream of the proximity threshold pipeline. It provides deterministic shoulder-to-knee distance trajectories based on articulated body motion (hip/knee hinges), giving the pipeline an idealized geometric reference for threshold tuning that is independent of physical sensor noise or node-specific bring-up.

## Role in Project Phoenix
- **Synthetic Baseline**: Provides a "clean" mathematical baseline for shoulder-knee distance during standard motions (lift/lower).
- **Threshold Tuning**: These trajectories can be used to tune and stress threshold logic without depending on a specific hardware node being available.
- **Geometry Verification**: Verification tests (`test_distance.py`) ensure the model's dimensions and joints produce distances that match closed-form geometry calculations.

## Artifacts
- `model.xml`: MJCF model of a torso + thigh + shin chain.
- `sweep.py`: Scripted kinematics sweep that exports `shoulder_knee.csv`.
- `test_distance.py`: Monotonicity and symmetry tests.
- `docs/domain_runs/PROX-MUJOCO-001/`: Contains the generated evidence CSV.

## Usage
To regenerate the ground truth trajectory:
```bash
python3 domains/SensorAgents/ProximityAgent/mujoco/sweep.py
```

To run the verification suite:
```bash
pytest domains/SensorAgents/ProximityAgent/mujoco/test_distance.py
```
