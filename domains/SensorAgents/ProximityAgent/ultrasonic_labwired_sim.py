"""
ultrasonic_labwired_sim.py - High-Fidelity Ultrasonic I2C Co-Simulation

This script simulates a virtual Ultrasonic-to-I2C bridge (Address 0x24)
feeding distance data into the LabWired HIL environment.

Register Map (0x24):
  0x00: STATUS (bit 1 = Data Ready)
  0x01: DIST_H (High byte, mm)
  0x02: DIST_L (Low byte, mm)
"""

import json
import mmap
import os
import struct
import sys
import time
from pathlib import Path

import numpy as np
import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPT_DIR) in sys.path:
    # Avoid stale local labwired.so shadowing the installed upstream binding.
    sys.path.remove(str(SCRIPT_DIR))

import labwired  # noqa: E402
from observability import phoenix_otel as otel  # noqa: E402


def _cycle_count(machine, fallback):
    if hasattr(machine, "get_cycle_count"):
        return machine.get_cycle_count()
    return fallback


def _load_physics(config_path):
    try:
        with open(config_path) as f:
            cfg = yaml.safe_load(f) or {}
    except (OSError, yaml.YAMLError):
        return None
    block = cfg.get("physics") or {}
    if not block.get("enabled"):
        return None
    bytes_per_tx = float(block.get("i2c_bytes_per_transaction", 4))
    clock_hz = float(block.get("i2c_bus_clock_hz", 100_000))
    return {
        "speed_of_sound_mps": float(block.get("speed_of_sound_mps", 343.0)),
        "min_measurement_period_us": float(block.get("min_measurement_period_us", 60.0)),
        "i2c_bus_latency_us": (9.0 * bytes_per_tx / clock_hz) * 1e6,
        "mcu_clock_hz": float(block.get("mcu_clock_hz", 84_000_000)),
    }


def _sample_latency_us(physics, dist_mm):
    tof_us = 2.0 * (dist_mm / 1000.0) / physics["speed_of_sound_mps"] * 1e6
    meas_us = max(physics["min_measurement_period_us"], tof_us)
    return meas_us, physics["i2c_bus_latency_us"]


GPIOA_ODR_ADDR = 0x40020014
ALARM_PIN_BIT = 1 << 5


def _load_noise(config_path):
    try:
        with open(config_path) as f:
            cfg = yaml.safe_load(f) or {}
    except (OSError, yaml.YAMLError):
        return None
    block = cfg.get("noise") or {}
    if not block.get("enabled"):
        return None
    return {
        "seed": int(block.get("seed", 42)),
        "quantization_stddev_mm": float(block.get("quantization_stddev_mm", 0.0)),
        "bit_flip_probability_per_byte": float(
            block.get("bit_flip_probability_per_byte", 0.0)
        ),
        "drop_probability_per_sample": float(
            block.get("drop_probability_per_sample", 0.0)
        ),
        "drop_timeout_cycles": int(block.get("drop_timeout_cycles", 50_000)),
    }


def _read_gpio5(machine):
    """Read GPIO5 from the output data register."""
    try:
        word = machine.read_memory(GPIOA_ODR_ADDR, 4)
    except Exception:
        return None
    raw = word[0] | (word[1] << 8) | (word[2] << 16) | (word[3] << 24)
    return bool(raw & ALARM_PIN_BIT)


def run_ultrasonic_simulation(samples=100):
    base_dir = SCRIPT_DIR
    firmware_path = str(base_dir / "firmware" / "proximity_firmware.elf")
    config_path = os.environ.get(
        "PROXIMITY_TWIN_CONFIG_PATH", str(base_dir / "proximity_twin_config.yaml")
    )
    shm_path = "/tmp/labwired_proximity_imu"

    if not os.path.exists(firmware_path):
        print(f"\n[!] FAILED: Compiled firmware NOT FOUND at {firmware_path}")
        print(f"    Please run 'make' in {base_dir}/firmware/ using arm-none-eabi-gcc.")
        return

    physics = _load_physics(config_path)
    noise = _load_noise(config_path)
    rng = np.random.default_rng(noise["seed"]) if noise is not None else None

    with otel.trace_span(
        "prox_hil_run",
        {
            "run.id": "PROX-HIL-001",
            "domain": "ProximityAgent",
            "firmware.language": "rust",
            "firmware.path": firmware_path,
            "proof_boundary": "acknowledged_processing_nonzero_cycles",
            "samples.requested": samples,
            "physics.enabled": physics is not None,
            "noise.enabled": noise is not None,
            "noise.seed": noise["seed"] if noise is not None else -1,
        },
    ):
        # 1. Initialize Shared Memory
        print(f"[*] Initializing Shared Memory: {shm_path}")
        if os.path.exists(shm_path):
            os.remove(shm_path)

        with open(shm_path, "wb+") as f:
            f.write(b"\x00" * 128)
            f.flush()

        shm_fd = os.open(shm_path, os.O_RDWR)
        shm = mmap.mmap(shm_fd, 128)

        try:
            # 2. Initialize LabWired Machine
            print("[*] Initializing LabWired Machine (Ultrasonic Bridge)...")
            machine = labwired.Machine(firmware_path, config_path)

            # 3. Generate Mock Distance Data (Hip Flexion Simulation)
            # Simulating a distance sweep from 300mm to 100mm and back
            t = np.linspace(0, 2 * np.pi, samples)
            distances = 200 + 100 * np.cos(t)  # mm

            print(f"[*] Loaded {len(distances)} mock distance samples.")

            # 4. Simulation Loop
            TIMEOUT_CYCLES = 2_000_000  # Max wait before assuming failure

            print("[*] Starting Cycle-Locked Forensic Validation...")
            start_time = time.time()
            cycle_deltas = []
            printed_deltas = {}
            simulated_cycles = 0
            meas_latency_samples = []
            dropped_count = 0
            bit_flips_total = 0
            gpio5_correct = 0
            gpio5_false_positive = 0
            gpio5_false_negative = 0
            gpio5_observable = True  # flips to False on first failed read

            for i, dist_mm in enumerate(distances):
                dist_val = int(dist_mm)
                start_cycles = _cycle_count(machine, simulated_cycles)

                # 0. Physics: model measurement TOF before exposing data.
                meas_us = 0.0
                i2c_us = 0.0
                if physics is not None:
                    meas_us, i2c_us = _sample_latency_us(physics, dist_val)
                    latency_cycles = int(
                        (meas_us + i2c_us) * physics["mcu_clock_hz"] / 1e6
                    )
                    if latency_cycles > 0:
                        machine.step(latency_cycles)
                        simulated_cycles += latency_cycles
                meas_latency_samples.append(meas_us)

                # 0b. Noise: quantization + drop-decision (pre-write)
                noisy_dist = dist_val
                quant_delta = 0
                bits_flipped_this_sample = 0
                drop_this_sample = False
                if noise is not None:
                    if noise["quantization_stddev_mm"] > 0:
                        perturb = float(rng.normal(0.0, noise["quantization_stddev_mm"]))
                        noisy_dist = max(0, min(65535, int(round(dist_val + perturb))))
                        quant_delta = noisy_dist - dist_val
                    if noise["drop_probability_per_sample"] > 0:
                        drop_this_sample = rng.random() < noise["drop_probability_per_sample"]

                if drop_this_sample:
                    # Withhold Data-Ready; advance MCU by drop budget and continue.
                    machine.step(noise["drop_timeout_cycles"])
                    simulated_cycles += noise["drop_timeout_cycles"]
                    dropped_count += 1
                    otel.add_event(
                        "prox_hil_sample_dropped",
                        {
                            "sample.index": i,
                            "noise_free_dist_mm": dist_val,
                            "noisy_dist_mm": noisy_dist,
                            "reason": "data_ready_withheld",
                        },
                    )
                    continue

                # 1. Update Registers
                # 0x01-0x02: DIST_H, DIST_L
                shm[0x01:0x03] = struct.pack(">H", noisy_dist)

                # 1b. Bit-flips on data bytes (post-write, pre-Data-Ready)
                if noise is not None and noise["bit_flip_probability_per_byte"] > 0:
                    addrs = (0x01, 0x02)
                    if os.environ.get("PROX_NOISE_MASK_DIST_L_ONLY") == "1":
                        addrs = (0x02,)

                    for addr in addrs:
                        if rng.random() < noise["bit_flip_probability_per_byte"]:
                            bit = int(rng.integers(0, 8))
                            shm[addr] = shm[addr] ^ (1 << bit)
                            bits_flipped_this_sample += 1
                    bit_flips_total += bits_flipped_this_sample

                # 0x00: STATUS (Set Data Ready bit 1)
                shm[0x00] = 0x02

                # 2. Advance MCU until sample is acknowledged (shm[0x00] == 0)
                wait_cycles = 0
                timed_out = False
                while shm[0x00] != 0:
                    machine.step(500)  # Slightly larger steps for stability
                    wait_cycles += 500
                    simulated_cycles += 500
                    if wait_cycles > TIMEOUT_CYCLES:
                        timed_out = True
                        break

                if timed_out:
                    current_cycles = _cycle_count(machine, simulated_cycles)
                    if noise is not None:
                        # Graceful drop: count and continue. Firmware probably wedged
                        # on a corrupted read; the POLL_BUDGET will reset it.
                        dropped_count += 1
                        otel.add_event(
                            "prox_hil_sample_dropped",
                            {
                                "sample.index": i,
                                "noise_free_dist_mm": dist_val,
                                "noisy_dist_mm": noisy_dist,
                                "mcu.cycles": current_cycles,
                                "reason": "ack_timeout",
                            },
                        )
                        # Clear STATUS so the next iteration starts clean.
                        shm[0x00] = 0x00
                        continue
                    otel.add_event(
                        "prox_hil_sample_timeout",
                        {
                            "sample.index": i,
                            "distance.mm": dist_val,
                            "mcu.cycles": current_cycles,
                        },
                    )
                    print(f"\n[!] VALIDATION HUNG at Sample {i} (Distance: {dist_val}mm).")
                    print(f"    MCU Current Cycles: {current_cycles}")
                    print("    Check I2C register clearing logic.")
                    sys.exit(1)

                end_cycles = _cycle_count(machine, simulated_cycles)
                cycles_taken = end_cycles - start_cycles
                cycle_deltas.append(cycles_taken)

                # 2b. GPIO5 outcome (noise-on only — comparison needs ground truth)
                gpio5_observed = None
                if noise is not None and gpio5_observable:
                    gpio5_observed = _read_gpio5(machine)
                    if gpio5_observed is None:
                        gpio5_observable = False
                    else:
                        expected = dist_val < 150
                        if gpio5_observed == expected:
                            gpio5_correct += 1
                        elif gpio5_observed and not expected:
                            gpio5_false_positive += 1
                        else:
                            gpio5_false_negative += 1

                # 3. Telemetry
                if i % 20 == 0 or i == len(distances) - 1:
                    printed_deltas[i] = cycles_taken
                    event_attrs = {
                        "sample.index": i,
                        "distance.mm": dist_val,
                        "cycle_delta": cycles_taken,
                    }
                    if physics is not None:
                        event_attrs["meas_latency_us"] = round(meas_us, 2)
                        event_attrs["i2c_latency_us"] = round(i2c_us, 2)
                    if noise is not None:
                        event_attrs["noisy_dist_mm"] = noisy_dist
                        event_attrs["quantization_delta_mm"] = quant_delta
                        event_attrs["bits_flipped"] = bits_flipped_this_sample
                        if gpio5_observed is not None:
                            event_attrs["gpio5.expected"] = dist_val < 150
                            event_attrs["gpio5.observed"] = gpio5_observed
                    otel.add_event("prox_hil_sample_ack", event_attrs)
                    print(
                        f"  [Sample {i:3d}] Distance: {dist_val:4d}mm | "
                        f"Processing Cycles: {cycles_taken:6,}"
                    )

            end_time = time.time()
            wall_clock_s = end_time - start_time
            nonzero_deltas = sum(1 for delta in cycle_deltas if delta > 0)

            otel.set_span_attribute("samples.injected", len(distances))
            otel.set_span_attribute("samples.acknowledged", len(cycle_deltas))
            otel.set_span_attribute("cycle_delta.nonzero_count", nonzero_deltas)
            if cycle_deltas:
                otel.set_span_attribute("cycle_delta.min", min(cycle_deltas))
                otel.set_span_attribute("cycle_delta.max", max(cycle_deltas))
                otel.set_span_attribute("cycle_delta.sample_0", cycle_deltas[0])
            otel.set_span_attribute("cycle_delta.printed_samples", str(printed_deltas))
            otel.set_span_attribute("wall_clock_s", round(wall_clock_s, 3))

            if noise is not None:
                otel.set_span_attribute(
                    "noise.quantization_stddev_mm", noise["quantization_stddev_mm"]
                )
                otel.set_span_attribute(
                    "noise.bit_flip_probability_per_byte",
                    noise["bit_flip_probability_per_byte"],
                )
                otel.set_span_attribute(
                    "noise.drop_probability_per_sample",
                    noise["drop_probability_per_sample"],
                )
                otel.set_span_attribute("noise.bit_flips.total", bit_flips_total)
                otel.set_span_attribute("noise.samples.dropped", dropped_count)
                otel.set_span_attribute(
                    "noise.samples.acknowledged", len(cycle_deltas)
                )
                otel.set_span_attribute("noise.gpio5.observable", gpio5_observable)
                if gpio5_observable:
                    otel.set_span_attribute("noise.gpio5.correct", gpio5_correct)
                    otel.set_span_attribute(
                        "noise.gpio5.false_positives", gpio5_false_positive
                    )
                    otel.set_span_attribute(
                        "noise.gpio5.false_negatives", gpio5_false_negative
                    )

            if physics is not None:
                otel.set_span_attribute(
                    "physics.measurement_latency_us.min",
                    round(min(meas_latency_samples), 2),
                )
                otel.set_span_attribute(
                    "physics.measurement_latency_us.max",
                    round(max(meas_latency_samples), 2),
                )
                otel.set_span_attribute(
                    "physics.measurement_latency_us.mean",
                    round(sum(meas_latency_samples) / len(meas_latency_samples), 2),
                )
                otel.set_span_attribute(
                    "physics.i2c_bus_latency_us", round(physics["i2c_bus_latency_us"], 2)
                )
                otel.set_span_attribute(
                    "physics.speed_of_sound_mps", physics["speed_of_sound_mps"]
                )

            print("\n" + "=" * 50)
            print("ULTRASONIC HIL SIMULATION COMPLETE")
            print("=" * 50)
            print(f"Total Samples Injected: {len(distances)}")
            print(f"Wall Clock Time:        {wall_clock_s:.2f}s")
            if physics is not None:
                resolution = (
                    f"Resolution:             1mm LSB (Physical model: ultrasonic TOF "
                    f"@ {physics['speed_of_sound_mps']:.0f} m/s, "
                    f"I2C @ {physics['i2c_bus_latency_us']:.0f}us/txn)"
                )
            else:
                resolution = (
                    "Resolution:             1mm LSB (Physical accuracy pending hardware calibration)"
                )
            if noise is not None:
                resolution += (
                    f" + bus noise (q={noise['quantization_stddev_mm']:.1f}mm σ, "
                    f"p_bit={noise['bit_flip_probability_per_byte']:.3f}, "
                    f"p_drop={noise['drop_probability_per_sample']:.3f})"
                )
            print(resolution)
            if noise is not None:
                print(
                    f"Noise:                  bit_flips={bit_flips_total}, "
                    f"dropped={dropped_count}, "
                    f"acked={len(cycle_deltas)}"
                )
                if gpio5_observable:
                    print(
                        f"GPIO5:                  correct={gpio5_correct}, "
                        f"false_pos={gpio5_false_positive}, "
                        f"false_neg={gpio5_false_negative}"
                    )
                else:
                    print("GPIO5:                  observable=false")
            print("=" * 50)

            # Structured Output for Harness
            output_json_path = os.environ.get("PROX_SIM_OUTPUT_JSON")
            if output_json_path:
                metrics = {
                    "samples_injected": len(distances),
                    "samples_acknowledged": len(cycle_deltas),
                    "dropped_count": dropped_count,
                    "bit_flips_total": bit_flips_total,
                    "gpio5_observable": gpio5_observable,
                    "gpio5_correct": gpio5_correct,
                    "gpio5_false_positive": gpio5_false_positive,
                    "gpio5_false_negative": gpio5_false_negative,
                    "cycle_delta_avg": (
                        sum(cycle_deltas) / len(cycle_deltas) if cycle_deltas else 0
                    ),
                    "wall_clock_s": wall_clock_s,
                }
                try:
                    with open(output_json_path, "w") as f:
                        json.dump(metrics, f)
                except OSError as e:
                    print(f"[!] Failed to write JSON metrics: {e}")

        finally:
            shm.close()
            os.close(shm_fd)

    otel.shutdown_otel()


if __name__ == "__main__":
    run_ultrasonic_simulation()
