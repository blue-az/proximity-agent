---
id: pbc-proximity-agent-single
title: ProximityAgent — Single-Sensor Close-Approach
context: proximity-single
status: verified
updated: 2026-06-09
tags:
  - proximity
  - hardware
  - hil
  - nrf52840
  - sensor
anchor: proximity-agent
---

# ProximityAgent — Single-Sensor Close-Approach

ProximityAgent is a firmware-backed single-sensor system running on an nRF52840 microcontroller with an HC-SR04 or RCWL-1601 ultrasonic sensor. It detects local close-approach events below a physics-derived distance threshold, signals them via GPIO, and manages battery-powered power constraints.

## Scope

- distance measurement via a single HC-SR04 or RCWL-1601 ultrasonic sensor
- close-approach alarm threshold enforcement (457mm application threshold; 330mm physics sanity bound)
- GPIO5 alarm signal behavior
- STATUS-bit handshake contract between harness and firmware
- HIL simulation path via LabWired shm_i2c bridge
- power characterization and battery-powered module current draw verification (HC-SR04 vs RCWL-1601)

## Non-goals

- multi-sensor coordination
- BLE communication or pairing
- solar-powered or grid-tied continuous power characterization

## Terms

| Term | Definition |
| --- | --- |
| Close-approach | A detected distance below the alarm threshold (457mm application threshold, empirically characterized 2026-06-11). |
| Alarm threshold | The physics-derived distance bound below which GPIO5 is asserted. |
| Data-ready | Firmware has written a distance sample and set the STATUS bit. |
| HIL | Hardware-in-the-Loop — firmware running against a virtual sensor via LabWired. |
| RCWL-1601 | Low-power (2.2mA) drop-in compatible ultrasonic ranging sensor operating at 3.3V–5V. |
| Battery-powered module | An untethered sensor module powered by a local LiPo battery rather than USB power. |

```pbc:glossary
- term: Close-approach
  definition: A detected distance below the alarm threshold (457mm application threshold, empirically characterized 2026-06-11).
- term: Alarm threshold
  definition: The physics-derived distance bound (330mm) below which GPIO5 is asserted.
- term: Data-ready
  definition: A harness-set STATUS bit indicating a new distance sample is available.
- term: HIL
  definition: Hardware-in-the-Loop — firmware running unmodified against a LabWired virtual sensor.
- term: RCWL-1601
  definition: Low-power (2.2mA) drop-in compatible ultrasonic ranging sensor operating at 3.3V–5V.
- term: Battery-powered module
  definition: An untethered sensor module powered by a local LiPo battery rather than USB power.
```

## Actors

```pbc:actors
- id: hcsr04
  name: HC-SR04 sensor
  type: hardware
  description: Ultrasonic distance sensor attached to the nRF52840 via GPIO pins.
- id: rcwl1601
  name: RCWL-1601 sensor
  type: hardware
  description: Low-power (2.2mA) drop-in compatible ultrasonic distance sensor attached to the nRF52840 via GPIO pins.
- id: firmware
  name: nRF52840 firmware
  type: system
  description: Compiled firmware executing on the microcontroller; polls the sensor, drives GPIO5, and supports low-power duty cycle control.
- id: harness
  name: External harness
  type: system
  description: Python runner that injects distance samples via the shm_i2c shared-memory bridge during HIL runs.
```

## States

```pbc:states
- id: idle
  definition: No distance sample is pending; firmware is polling STATUS.
  user_access: none
- id: data_ready
  definition: Harness has written a distance sample and set STATUS bit 1.
  user_access: none
- id: alert
  definition: Firmware has read a distance below the alarm threshold and asserted GPIO5.
  user_access: none
- id: acknowledged
  definition: Firmware has cleared the STATUS bit; harness may write the next sample.
  user_access: none
```

## Rules

```pbc:rules
- id: PROX-RUL-001
  name: Physics-derived sanity bound
  rule: Readings above 330mm are discarded as physically unreliable — derived from the HC-SR04/RCWL-1601 minimum reliable detection range. Only readings ≤330mm are passed to the alarm evaluation path.
  trust: trusted
- id: PROX-RUL-001b
  name: Application alarm threshold
  rule: The close-approach alarm threshold is set at 457mm (18 inches), empirically characterized via battery-powered body-worn prototype (2026-06-11). A reading below 457mm and within the 330mm sanity bound triggers GPIO5 assertion.
  trust: trusted
- id: PROX-RUL-002
  name: STATUS-bit handshake is mandatory
  rule: The firmware must not read DIST_H/DIST_L until STATUS bit 1 is set. The harness must not write the next sample until STATUS bit 1 is cleared by firmware.
  trust: trusted
- id: PROX-RUL-003
  name: Single-read alarm
  rule: A single distance reading below threshold is sufficient to assert GPIO5. No redundant-read averaging is applied in the current firmware.
  trust: provisional
- id: PROX-RUL-004
  name: GPIO5 is the only alarm output
  rule: The alarm surface is GPIO5 assertion only. No BLE notification, no UART output, no secondary signal.
  trust: trusted
- id: PROX-RUL-005
  name: Sensor power rail compatibility
  rule: The RCWL-1601 sensor must be powered from the nRF52840's 3.3V rail to ensure the echo output logic level stays at 3.3V to protect the MCU's GPIO pins.
  trust: trusted
- id: PROX-RUL-006
  name: Low-power battery-powered constraint
  rule: The average current draw of the proximity module during active sampling must utilize the low-power 2.2mA mode of the RCWL-1601 to support untethered battery operation.
  trust: trusted
```

## Behaviors

```pbc:behavior
id: PROX-BHV-001
name: Inject distance sample
actor: harness
description: The external harness writes a two-byte distance value (DIST_H, DIST_L) to the shm_i2c shared-memory file and sets STATUS bit 1 to signal data-ready.
trust: trusted
```

```pbc:preconditions
- STATUS bit 1 is cleared (previous sample acknowledged).
- The shm_i2c bridge is initialized and the firmware is running.
```

```pbc:trigger
The harness advances to the next sample in the replay sequence.
```

```pbc:outcomes
- DIST_H and DIST_L contain the new distance value.
- STATUS bit 1 is set.
- Firmware polling loop detects data-ready on its next cycle.
```

```pbc:behavior
id: PROX-BHV-002
name: Read distance and evaluate threshold
actor: firmware
description: The firmware polls STATUS, reads the two-byte distance when data-ready, and compares it against the alarm threshold.
trust: trusted
```

```pbc:preconditions
- STATUS bit 1 is set.
- DIST_H and DIST_L contain a valid distance sample.
```

```pbc:trigger
Firmware polling loop detects STATUS bit 1 set.
```

```pbc:outcomes
- Firmware reads DIST_H and DIST_L.
- If distance ≤ 457mm (and within the 330mm sanity bound), GPIO5 is asserted (PROX-BHV-003).
- STATUS bit 1 is cleared (acknowledged).
```

```pbc:behavior
id: PROX-BHV-003
name: Assert GPIO5 alarm
actor: firmware
description: The firmware asserts GPIO5 when a distance reading falls below the alarm threshold.
trust: provisional
```

```pbc:preconditions
- A distance sample has been read from DIST_H/DIST_L.
- The computed distance is below the alarm threshold (330mm).
```

```pbc:trigger
Distance comparison evaluates to below-threshold.
```

```pbc:outcomes
- GPIO5 is asserted.
- The alarm state persists until the next polling cycle.
```

## Transitions

```pbc:transitions
- from: idle
  to: data_ready
  condition: Harness writes a distance sample and sets STATUS bit 1.
- from: data_ready
  to: acknowledged
  condition: Firmware reads the distance sample and clears STATUS bit 1.
- from: acknowledged
  to: alert
  condition: The distance read was below the alarm threshold (330mm).
- from: acknowledged
  to: idle
  condition: The distance read was at or above the alarm threshold.
- from: alert
  to: idle
  condition: Next polling cycle begins; GPIO5 de-asserted pending next sample.
```

## Provenance

```pbc:provenance
- ref: docs/domain_runs/PROX-HIL-001/report.md
  confidence: verified
  note: HIL-001 materialized subset proof — firmware runs unmodified against LabWired virtual sensor.
- ref: docs/domain_runs/PROX-SWEEP-001/report.md
  confidence: verified
  note: Fault-tolerance sweep confirmed 330mm threshold via DIST_H structural FN bias analysis.
- ref: docs/domain_runs/PROX-HIL-003/report.md
  confidence: verified
  note: PROX-HIL-003 physical replay co-simulation verified 3,900 physically captured samples with 99.9% alarm accuracy.
```