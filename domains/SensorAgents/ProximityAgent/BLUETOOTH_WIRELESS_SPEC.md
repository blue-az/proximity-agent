# Specification: Bluetooth Wireless Transition (V2 Hardware)

**Target**: Transition from Wired (Speaker Wire) to Wireless (BLE) Interface.
**Drafted by**: Proximity Agent (Self-Documentation)

## 1. Objective
Replace the physical speaker wire tether between the shoulder and knee sensors with a Bluetooth Low Energy (BLE) wireless handoff to improve patient mobility and adherence.

## 2. Bluetooth Latency Constraints
Crucially, the wireless handoff must account for the latency impact on the "Audible Alert" feedback loop.
- **Real-Time Requirement**: < 100ms end-to-end latency for biofeedback to be perceived as "instant" by the patient.
- **BLE Limit**: BLE connections can introduce 15ms-50ms jitter.
- **Mitigation**: The "Peak Flexion Detection" logic (dist == 0) must be executed on the **Edge Device** (Knee Sensor) rather than waiting for the packet to reach a central hub, ensuring the audible buzzer triggers within the safe real-time window.

## 3. Communication Protocol
The virtual I2C Address **0x24** will be mapped to a standard **BLE Characteristic**.

- **UUID (Flexion Service)**: `0xFD01`
- **Characteristic (Distance Data)**: `0xFD02` (NOTIFY)
- **Packet Format**: `[STATUS_BYTE, DIST_HIGH, DIST_LOW, TIMESTAMP_MS_L, TIMESTAMP_MS_H]`

## 4. Power Profile
To support post-operative monitoring for 14+ days:
- **Duty Cycle**: Sensor remains in deep sleep until a "Measurement Start" bit is toggled via BLE.
- **Rate**: 100Hz sampling during active exercise sets; 0Hz during rest.

## 5. HIL Simulation Compatibility
The existing LabWired `proximity_twin_config.yaml` can remain largely intact. We will simulate the BLE latency by adding a **Stochastic Delay Buffer** to the `ultrasonic_labwired_sim.py` driver, testing the system's resilience to packet loss and connection jitter.
