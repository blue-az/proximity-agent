---
id: pbc-proximity-agent-dual
title: Coordinated ProximityAgent — Dual-Node Matched-Distance
context: proximity-dual
status: verified
updated: 2026-06-09
tags:
  - proximity
  - hardware
  - ble
  - nrf52840
  - coordinated
anchor: coordinated-proximity
---

# Coordinated ProximityAgent — Dual-Node Matched-Distance

The Coordinated ProximityAgent is a multi-node system where two nRF52840 nodes exchange local HC-SR04 or RCWL-1601 sensor distance readings over BLE. It detects close-approach based on both nodes registering matching distance changes (matched-distance approach), isolating true physical proximity from background environment noise.

## Scope

- BLE paired-node distance value broadcast and exchange
- Coordinated matched-distance close-approach detection logic
- MuJoCo geometry baseline reference for threshold-tuning
- Dual-sensor HC-SR04 or RCWL-1601 pair simulation and protocol validation

## Non-goals

- Local GPIO5 single-sensor threshold alarm behavior (handled in single-sensor spec)
- Direct shm_i2c single-sensor HIL validation

## Terms

| Term | Definition |
| --- | --- |
| Matched-distance | An approach where both nodes record a matching distance reduction within a tight temporal window. |
| Geometry baseline | The MuJoCo simulator-derived physical model used to establish threshold limits. |
| Node pairing | A BLE pairing connection established between node alpha and node beta. |
| RCWL-1601 | Low-power (2.2mA) drop-in compatible ultrasonic ranging sensor operating at 3.3V–5V. |

```pbc:glossary
- term: Matched-distance
  definition: A coordinated state where both paired nodes register matching distance reductions within a 50ms window.
- term: Geometry baseline
  definition: The physics-derived model in MuJoCo confirming the 330mm distance boundary matches physical geometry limits.
- term: Node pairing
  definition: The BLE communication link established between node alpha and node beta.
- term: RCWL-1601
  definition: Low-power (2.2mA) drop-in compatible ultrasonic ranging sensor operating at 3.3V–5V.
```

## Actors

```pbc:actors
- id: node_alpha
  name: Local node (Alpha)
  type: system
  description: The local nRF52840 sensor node reading its local HC-SR04 or RCWL-1601 sensor.
- id: node_beta
  name: Peer node (Beta)
  type: system
  description: The remote nRF52840 sensor node transmitting local HC-SR04 or RCWL-1601 distance data over BLE.
- id: ble_protocol
  name: BLE transport layer
  type: system
  description: Bluetooth Low Energy link handling distance packet broadcast and synchronization.
- id: mujoco_simulator
  name: MuJoCo physics simulator
  type: external
  description: The physics engine used to establish the geometry baseline for matched-distance validation.
```

## States

```pbc:states
- id: unpaired
  definition: Nodes are active but have not established a BLE connection.
  user_access: none
- id: ble_paired
  definition: Node alpha and node beta have paired and are transmitting distance packets.
  user_access: none
- id: monitoring
  definition: Both nodes are successfully exchanging matched distance samples.
  user_access: none
- id: coordinated_alert
  definition: Both nodes register matched-distance close approach and trigger coordinated proximity alarm.
  user_access: none
```

## Rules

```pbc:rules
- id: DPROX-RUL-001
  name: Coordinated matched-distance threshold
  rule: Proximity alert requires both node alpha and node beta to independently record distance readings below 330mm, with the readings matching within ±5% deviation.
  trust: trusted
- id: DPROX-RUL-002
  name: MuJoCo geometry validation baseline
  rule: The 330mm threshold is anchored against the MuJoCo geometry simulation model. Changing this threshold requires re-running the physics model to verify obstacle avoidance constraints.
  trust: trusted
- id: DPROX-RUL-003
  name: Coordinated synchronization window
  rule: Coordinated alert evaluations require a synchronized sample window. If BLE packets from the peer are not received within a 50ms frame, the evaluation is gated as invalid.
  trust: provisional
- id: DPROX-RUL-004
  name: Dual-sensor battery safety
  rule: When utilizing RCWL-1601 sensors on both nodes, both sensors must be powered by their respective node's 3.3V rail to prevent 5V logic damage to the nRF52840 GPIOs.
  trust: trusted
```

## Behaviors

```pbc:behavior
id: DPROX-BHV-001
name: Broadcast distance sample
actor: node_alpha
description: The local node broadcasts its current validated distance reading to the peer node via BLE protocol packets.
trust: trusted
```

```pbc:preconditions
- Node alpha has retrieved a valid distance sample from its local sensor.
- BLE pairing state is active.
```

```pbc:trigger
Local distance sample is processed.
```

```pbc:outcomes
- Distance value package is queued on the BLE TX stack.
- Peer node receives the distance packet.
```

```pbc:behavior
id: DPROX-BHV-002
name: Evaluate peer reading and match proximity
actor: node_alpha
description: Node alpha compares its local distance reading against the BLE-received peer distance reading within the 50ms synchronization window.
trust: trusted
```

```pbc:preconditions
- Local distance is read.
- Peer distance is received via BLE.
- Peer distance timestamp is within 50ms of local sample.
```

```pbc:trigger
A new synchronized BLE packet is popped from the RX queue.
```

```pbc:outcomes
- If both readings < 330mm and match within 5% tolerance, advance to coordinated_alert.
- Otherwise, remain in monitoring state.
```

```pbc:behavior
id: DPROX-BHV-003
name: Signal coordinated alert
actor: node_alpha
description: Node alpha asserts its proximity alarm signal when coordinated matched-distance conditions are fully satisfied.
trust: provisional
```

```pbc:preconditions
- Matched-distance evaluation (DPROX-BHV-002) returns PASS.
```

```pbc:trigger
Coordinated matching condition evaluated to true.
```

```pbc:outcomes
- Coordinated alarm is flagged on the node.
- Alert remains active while matching samples persist.
```

## Transitions

```pbc:transitions
- from: unpaired
  to: ble_paired
  condition: Node alpha and node beta establish a BLE pairing session.
- from: ble_paired
  to: monitoring
  condition: First synchronized distance packet exchange succeeds.
- from: monitoring
  to: coordinated_alert
  condition: Both nodes register matched-distance readings < 330mm within 50ms.
- from: coordinated_alert
  to: monitoring
  condition: Distance readings return to normal range or mismatch is detected.
- from: monitoring
  to: unpaired
  condition: BLE connection is lost.
```

## Provenance

```pbc:provenance
- ref: docs/domain_runs/PROX-BENCH-003/2026-05-26_session_close.md
  confidence: verified
  note: BENCH-003 physical trace confirmed 30-sample BLE paired-sensor coordinated matched-distance exchange.
- ref: tests/test_hcsr04_pair_sim.py
  confidence: verified
  note: Pair simulation test confirms protocol handshake and matched-distance detection logic.
- ref: docs/domain_runs/PROX-HIL-003/report.md
  confidence: verified
  note: PROX-HIL-003 physical replay co-simulation verified 3,900 physically captured samples with 99.9% alarm accuracy.
- ref: docs/handoffs/z13_to_desktop_dual_node_2026-06-10.md
  confidence: verified
  note: Dual-node battery-powered untethered BLE paired-sensor distance exchange confirmed on physical hardware. 
```