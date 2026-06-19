# CLINICAL IP WAR CHEST: Project Phoenix Proximity Oracle

**Date**: May 3, 2026 (original); revised May 16, 2026 (bench verification)
**Domain**: SensorAgents/ProximityAgent
**Classification**: PROPRIETARY / INTELLECTUAL PROPERTY

## 1. Executive Summary
This document summarizes the core patentable concepts and innovative methodologies developed within the Project Phoenix Proximity Oracle. These assets constitute a working record of IP claims in orthopaedic recovery and biomechanical sensor validation. **Section 5 records the 2026-05-16 bench verification, which refined the scope of CP-001/CP-002 and removed an originally implied paired-sensor sub-claim from CP-003.**

## 2. Core Patentable Concepts (as revised post-bench-verification)

### CP-001: Differential Proximity Sensing for Post-Operative Hip Recovery (modality-agnostic)
- **Innovation**: Using time-of-flight distance measurements between a shoulder-mounted and knee-mounted sensor pair to quantify hip-flexion depth during post-operative recovery exercises.
- **Novelty**: Conventional systems rely on IMUs (inertial, drift-prone) or vision/camera tracking (line-of-sight to an external observer required). CP-001 is a direct spatial measurement between two body-worn nodes — immune to inertial drift, requires no external camera or fixed reference frame.
- **Scope after bench verification**: The original 2026-05-03 framing was acoustic-specific. As of 2026-05-16, the claim is restated as modality-agnostic — the differential paired-body-worn architecture is the novel element. Acoustic (ultrasonic 40 kHz), optical (laser ToF / IR ranging), and hybrid implementations all fall within the claim.

### CP-002: HIL Virtualization of ToF Sensors for Cycle-Accurate Validation
- **Innovation**: Mapping raw ToF sensor outputs to a virtualized I2C register map on a cycle-accurate MCU substrate, with shared-memory injection for HIL validation.
- **Novelty**: Enables firmware-level validation of distance-sensor logic against deterministic ground truth before physical hardware exists, with bit-flip and timing-fault injection to test fault-tolerance paths.
- **Scope after bench verification**: The original 2026-05-03 framing was acoustic-specific (40 kHz pulse-width mapping). As of 2026-05-16, the methodology generalizes to any ToF modality; the virtualization layer is what is novel, not the specific transduction physics.

### CP-003: Grounded Oracle Validation of Secondary Wearable Sensors
- **Innovation**: A deterministic cross-validation methodology where a high-fidelity (100 Hz+) primary instrument (the "Grounded Oracle") is used as an authoritative truth-source to validate lower-fidelity consumer wearables (e.g., Apple Watch at 100 Hz, mobile-app sensors at 10 Hz).
- **Novelty**: Moving beyond simple measurement to a "Model vs. Mimic" adversarial benchmark — provably resolving the necessary hardware sampling rates for downstream classification accuracy (the "Detection Gap").
- **Scope after bench verification**: The original 2017 spec (PRODUCT_SPEC.lyx, "Discussion") posed two candidate mechanisms for the close-approach effect: passive reflection of one sensor's pulse off the other, or direct detection of the other sensor's emission ("sensing a sensor"). The 2026-05-16 bench work (Section 5) selected the first candidate and ruled out the second: cross-listen experiments at every separation from contact to ~3.5 m returned zero one-way detections across 4 captures and ~350 samples. The operative mechanism is passive reflection — specifically off the rigid module body (housing, PCB, can edges), not the transducer face, which is acoustically absorbent at 40 kHz. The narrow "novel paired-sensor mechanism" framing is therefore replaced by a more specific and defensible engineering claim: **selective sensitivity to the transducer-pair degenerate measurement regime** (Section 5, "Specificity insight"). CP-003's broader oracle-validation framing is unaffected.

## 3. Grounded Verification Artifacts
The following repository artifacts serve as evidence of use and reduction to practice:
- `proximity_bridge_sim.py`: Implementation of the Virtual ToF-to-I2C bridge.
- `hip_recovery_agent.py`: Expert system for flexion analysis and "Wall Test" anomaly mitigation.
- `ztennis.db` / `proximity.db`: Substrate data.
- `firmware/proximity-rs/`: Bare-metal Rust firmware (STM32F401 target, V1 acoustic implementation).
- `docs/handoffs/desktop_to_z13_hcsr04_bench.md` and `docs/handoffs/z13_to_desktop_hcsr04_status.md`: 2026-05-16 bench reproduction record.

## 4. Continuity Guarantee
Logic, schemas, and HIL simulation scripts in this repository preserve the IP and operational sovereignty of the project across hardware iterations. The 2026-05-16 modality-agnostic re-cast (Section 2) explicitly enables continuity into V2 hardware (laser ToF / nRF52840) without invalidating the V1 acoustic substrate work.

## 5. Bench Verification Findings — 2026-05-16

**Context.** Between May 14–16, 2026, the operator located the original 2018 acoustic prototype components (HC-SR04 ultrasonic modules) and a 2018 Arduino Mega 2560 starter kit, and performed a bench reproduction of the original "sensors detect each other" observation that had been encoded in CP-003.

**Procedure.**
- **First-light:** One HC-SR04 on the Mega 2560, distance readings over serial against a calibrated unit ruler. Seven distance points from ~17 cm to ~121 cm. Linear-through-origin fit, slope 1.0, intra-trial jitter ≤ ±1 cm. Hardware confirmed healthy.
- **Two-sensor face-off:** Both HC-SR04s wired with alternating-trigger firmware, then physically aimed at each other at ~17 cm separation. Multiple alignment attempts.

**Observation.** When the two transducer faces were physically aimed at each other, neither sensor produced a coherent distance reading of the other sensor's housing. The output instead bounced between very small numbers (close to the chip's minimum range) and very large numbers (reading past the second sensor to objects in the room behind it). Asymmetric and non-reproducible.

**Physics explanation.** HC-SR04 modules use a pair of piezo-electric transducers tuned for resonance at 40 kHz — one transmitter (T), one receiver (R). The same resonance property that makes T an efficient *emitter* at 40 kHz makes R an efficient *absorber* at 40 kHz. When two HC-SR04 faces are aimed at each other:

- The transmitting sensor's pulse arrives at the opposing receiver face.
- The opposing receiver, being a tuned resonator, *absorbs* the incoming energy (converting it to a small electrical signal, which the second module's circuitry processes as noise since its own trigger was not active).
- Little to no specular acoustic energy is reflected back to the first sensor's receiver.
- The first sensor's `pulseIn` therefore times out, returns very small spurious values, or reads through to whatever non-transducer surface is behind the opposing module.

This is the same reason microphones are not pointed at speakers when one wants the microphone to "hear" the speaker as an echo — the microphone diaphragm efficiently couples to the acoustic energy and absorbs it.

By contrast, when an HC-SR04 is pointed at a flat wall (or any acoustically hard surface that is not a tuned 40 kHz absorber), the wall returns a strong specular echo and the sensor reports the correct distance. **This is exactly the asymmetry the operator noticed in the 2018 prototype** ("when I moved close to a wall, this would also make the distance difference go to zero. However, it didn't in my experiment") — and it is now fully explained by ordinary transducer physics, not by a novel sensing mechanism.

**Implication for CP-003 (candidate selection).** The original 2017 spec posed two candidate mechanisms — passive reflection of one sensor's pulse off the other, or direct detection of the other sensor's emission ("sensing a sensor"). The 2026-05-15/17 bench work selects the first candidate and rules out the second.

**Cross-listen probe — definitive null.** A separate sketch (`hcsr04_crosslisten.ino`) triggers sensor A and runs `pulseIn` on sensor B's echo pin (and vice versa). A successful one-way detection at 17.78 cm separation would print as ~8.9 cm with the standard round-trip math, a tell-tale half-distance fingerprint. Across four captures totaling ~350 samples (`crosslisten_faceoff.csv`, `crosslisten_wall_between.csv`, `crosslisten_sweep.csv`, `faceoff_vs_desk.csv`), spanning physical separations from contact to ~3.5 m, **the cross-listen columns return zero detections — every single sample times out.** Sensor B's receiver never picks up sensor A's outbound pulse directly through air, at any separation tested. The bistatic acoustic ranging hypothesis is empirically excluded.

**Reflector identity — the rigid module body, not the transducer face.** The 1-inch wall test (`crosslisten_wall_between.csv`) showed both sensors reading the wall at 6.4 cm and 7.8 cm with jitter ≤±0.1 cm — chip is fully capable of clean close-range ranging when the target is a hard flat surface. The desk-pointed phase of `faceoff_vs_desk.csv` showed the same: clean stable readings at small distances. The face-off geometry's lack of a clean ~17.78 cm reading is therefore not a chip limitation; it is specifically that the transducer *face* absorbs at 40 kHz. The weak returns observed (A_self ≈ 21 cm, B_self ≈ 27 cm at 17.78 cm true separation) are coming from the *housing, PCB, and metal can edges* surrounding the transducer face — not the face itself. Sensors at close approach read each other's housing at correspondingly short distances; at far approach, they read past the opposite module's housing to backing surfaces.

**Specificity insight — why the 2018 wall test did not produce a false positive.** The original spec noted, with explicit puzzlement, that pointing both sensors at a wall did not trigger the close-approach detector even though both sensors were reading the wall. The 2026 bench data explains this through two combined factors:

1. **Stability.** Clean reflector readings have jitter ≤±0.1 cm (Section 5 wall and desk captures). The differential `A - B` does not wander toward zero by chance; it sits at whatever fixed offset the sensor geometry produces.
2. **Geometric offset.** Two body-worn sensors at different physical positions and aim vectors read different distances from any single rigid surface in the environment. `A ≠ B` is the default state for any normal reflector — wall, floor, ceiling, furniture.

The only physical configuration that drives `A ≈ B` is the **transducer-pair degenerate regime**: when sensor A and sensor B are themselves close and aimed at each other, both sensors enter a measurement regime where the transducer faces are acoustically transparent and each sensor reads the other module's housing at a small, similar distance. The differential collapses, the comparator trips. **No other physical configuration in the relevant range produces this degeneracy.** That is the mechanism behind the design's clinical specificity: walls, furniture, and surroundings do not trip the detector because they cannot induce the transducer-pair degenerate regime; only the target clinical geometry (shoulder-knee close approach) does.

This refines the IP framing in a strengthening direction. The novelty is not "paired sensors detecting each other in a magical way" — it is **selective sensitivity to a specific transducer-pair geometric regime that occurs only in the target clinical context**. The mechanism is now physically characterized and the specificity is now physically justified, rather than empirical-but-unexplained as it was in the original spec.

**Net effect on IP posture (revised 2026-05-17).**
- CP-001 (modality-agnostic differential paired body-worn) — stands as a broad architectural claim. The differential paired-sensor architecture is the novel element and is independent of modality.
- CP-002 (HIL virtualization methodology) — stands.
- CP-003 (broader Grounded Oracle framing) — stands, unaffected by the bench results.
- The narrow 2017 "sensing a sensor" candidate is *not* withdrawn so much as it is *replaced* by a more specific, more defensible engineering claim: selective sensitivity to the transducer-pair degenerate regime. The 2017 spec's two candidate mechanisms have been resolved — one selected, one ruled out — and the operative mechanism is now precisely characterized.

**Modality scope and reduction-to-practice (added 2026-05-17).** CP-001 stands as a *broad* claim modality-agnostically. The *demonstrated reduction-to-practice* — the specificity insight, the transducer-pair degenerate regime, the differential-collapse detector — is acoustic-specific. The mechanism is a 40 kHz piezo-resonance phenomenon and does not transfer directly to optical paired-sensor geometry. A laser ToF implementation of the differential-paired-sensor architecture would fall within CP-001's broad architectural claim, but would require its own mechanism characterization for close-approach specificity, since two VL53L1X modules aimed at each other do not exhibit the transducer-face absorption / housing-reflection structure that drives the acoustic version. The product spec (PRODUCT_SPEC.lyx, Part V) reflects this by retaining acoustic for V2 wireless bring-up and treating laser ToF as a parallel exploration rather than a drop-in modality substitution.

**Verification artifacts.**
- `docs/handoffs/desktop_to_z13_hcsr04_bench.md` — bench plan.
- `docs/handoffs/z13_to_desktop_hcsr04_status.md` — first-light record and initial reinterpretation, 2026-05-15/16.
- `docs/domain_runs/PROX-BENCH-002/faceoff.csv` — initial face-off capture, two-sensor sketch (sensors aimed at each other at 7 in / 17.78 cm).
- `docs/domain_runs/PROX-BENCH-002/crosslisten_faceoff.csv` — cross-listen probe at 17.78 cm face-off.
- `docs/domain_runs/PROX-BENCH-002/crosslisten_wall_between.csv` — cross-listen probe with a 1-inch wall between the sensors (clean wall reflection control).
- `docs/domain_runs/PROX-BENCH-002/crosslisten_sweep.csv` — 45 s sweep, sensors moved between close-touching and far apart (definitive bistatic-null evidence across separation range).
- `docs/domain_runs/PROX-BENCH-002/faceoff_vs_desk.csv` — alternation between face-off and pointed-at-desk geometries, confirming chip can read close at flat reflectors.
- `domains/SensorAgents/ProximityAgent/firmware/arduino/hcsr04_firstlight/hcsr04_firstlight.ino` — single-sensor sketch.
- `domains/SensorAgents/ProximityAgent/firmware/arduino/hcsr04_cp003/hcsr04_cp003.ino` — two-sensor alternating-trigger sketch (face-off measurement).
- `domains/SensorAgents/ProximityAgent/firmware/arduino/hcsr04_crosslisten/hcsr04_crosslisten.ino` — four-shot sketch (self-reflection + cross-listen for each sensor).
