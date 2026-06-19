# ProximityAgent

A standalone extraction of one **Project Phoenix / Bulkhead τ** domain: a deterministic,
SOP-driven expert system for **proximity sensing** with co-located **ultrasonic (RCWL-1601/HC-SR04)**
and **laser time-of-flight (VL53L1X)** sensors, validated in **hardware-in-the-loop simulation**
against the [LabWired](https://github.com/w1ne/labwired-core) firmware simulator.

## What's here
- `domains/SensorAgents/ProximityAgent/` — the domain: NL→plan tools, HIL sims, analysis.
- `*.pbc.md` charters — the governing **Product Behavior Contracts** (parsed at runtime):
  `proximity_agent.pbc.md` (single-sensor) and `dual_proximity_agent.pbc.md` (multi-node BLE matched-distance).
- `firmware/` — STM32/nRF52840 firmware (Arduino sketches + a Rust crate), including the
  co-located dual-sensor rig (`vl53l1x_dual_sensor`, `hcsr04_ble_peripheral`).
- `docs/domain_runs/` — verification evidence (e.g. `PROX-HIL-003` alarm accuracy; `PROX-XSENSOR-001`
  laser-vs-ultrasonic bench captures).

## Standalone notes
- Extracted from a monorepo. `observability/` and `core/report_builder.py` are **local no-op stubs**
  (the originals are parent-repo infrastructure); `domains/base.py` + `dto.py` are the real shared base classes.
- `labwired` is an **external dependency** — the LabWired pyo3 binding (build from `w1ne/labwired-core`).
- **Runtime caveat:** the HIL sims need the `labwired` binding plus a built firmware ELF. This snapshot is
  intended for **reading/inspection**; it is not guaranteed runnable as-is without that setup.

## Credit
Simulation substrate co-developed with Andrii Shylenko / LabWired.
