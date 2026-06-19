# ProximityAgent Current Status Index

**Date: 2026-06-02**

This file provides a high-level map of the ProximityAgent domain. It distinguishes between physical hardware evidence, simulation fixtures, and synthetic data replay. **Future agents should read this first before interacting with hardware or proposing changes.**

## 1. Primary Source of Truth
- **[PRODUCT_SPEC.lyx](PRODUCT_SPEC.lyx)**: The canonical, technical source of truth for current ProximityAgent status, architecture, and requirements.

## 2. Hardware Status
- **PROX-BENCH-003 (Paired-Sensor Wireless Bench)**: **CLOSED**.
    - Wireless paired-sensor bring-up is complete and verified.
    - Two nRF52840 nodes exchange distance data over BLE to detect matched-distance close approach.
    - Status reference: [PRODUCT_SPEC.lyx](PRODUCT_SPEC.lyx) and [docs/domain_runs/PROX-BENCH-003/2026-05-26_session_close.md](../../../docs/domain_runs/PROX-BENCH-003/2026-05-26_session_close.md) (Note: May 26 snapshot is superseded by final closeout commits).

## 3. Simulation & Replay Status

### Hardware-in-the-Loop (HIL)
- **PROX-HIL-001**: **Materialized Subset Proof**.
    - Successfully transitioned from C draft to a materialized Rust substrate (`proximity-rs`).
    - Demonstrated material MCU cycle advancement and I2C handshake acknowledgment.
    - Reference: [docs/domain_runs/PROX-HIL-001/report.md](../../../docs/domain_runs/PROX-HIL-001/report.md).
- **PROX-HIL-002**: **Functional Database Replay (QUARANTINED)**.
    - Verified that firmware drives the alarm threshold (GPIO5) deterministically based on database-sourced readings.
    - **Quarantine Reason**: Uses an undocumented database session (`FALL SIMULATION`). It proves threshold logic but **does not** establish physical sensor provenance.
    - Reference: [docs/domain_runs/PROX-HIL-002/report.md](../../../docs/domain_runs/PROX-HIL-002/report.md).

### Pure Simulation & Modeling
- **HC-SR04 Pair Sim ([hcsr04_pair_sim.py](hcsr04_pair_sim.py))**: **Protocol-Level Fixture**.
    - Models two sensors at the HC-SR04 GPIO protocol level for firmware-adjacent unit testing.
    - **Boundary**: Does not simulate acoustic physics or the bench-observed close-approach effect.
- **MuJoCo Geometry Generator ([mujoco/](mujoco/))**: **Geometry / Kinematics Baseline**.
    - Provides a noise-free mathematical baseline for shoulder-to-knee distances during articulated body motion.
    - **Boundary**: Used for threshold-tuning and geometric reference; not a sensor transduction proof.

## 4. Evidence Boundaries

| Artifact | Evidence Type | Physical Provenance? |
| :--- | :--- | :--- |
| **PROX-BENCH-003** | Physical Hardware | **YES** (nRF52840 + HC-SR04; operator-held video remains uncommitted evidence) |
| **PROX-HIL-001** | Substrate Proof | No (Simulated MCU) |
| **PROX-HIL-002** | Logic/Replay | No (Database Replay) |
| **MuJoCo** | Mathematical/Geometric | No (Synthetic) |
| **HC-SR04 Sim** | Protocol/Interface | No (Synthetic) |

## 5. Next Gates
1. **Create a documented physical-capture replay**: Replay a physically captured proximity session with documented provenance through the HIL path before any `real_data: true` claim.
2. **Provenance Documentation**: Explicitly link database sessions to documented bench capture runs.
3. **Simulation Fidelity**: (Optional) Upgrade simulators to incorporate bench-derived acoustic interference/overlap models.
