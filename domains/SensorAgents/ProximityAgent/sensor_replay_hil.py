"""
sensor_replay_hil.py - Database-Driven Proximity Sensor Co-Simulation

This script replays proximity distance readings from proximity.db into the
LabWired HIL environment, validating cycle-locked firmware processing. The
default Session 3 ("FALL SIMULATION") has undocumented provenance and must not
be treated as physical sensor capture evidence without an external run record.

Register Map (0x24):
  0x00: STATUS (bit 1 = Data Ready)
  0x01: DIST_H (High byte, mm)
  0x02: DIST_L (Low byte, mm)
"""

import json
import mmap
import os
import sqlite3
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
GPIOA_BSRR_ADDR = 0x40020018
ALARM_PIN_BIT = 1 << 5
ALARM_PIN_RESET_BIT = 1 << (5 + 16)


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


def _read_u32(machine, addr):
    try:
        word = machine.read_memory(addr, 4)
    except Exception:
        return None
    return word[0] | (word[1] << 8) | (word[2] << 16) | (word[3] << 24)


def _gpio5_from_bsrr(raw):
    if raw is None:
        return None
    if raw & ALARM_PIN_RESET_BIT:
        return False
    if raw & ALARM_PIN_BIT:
        return True
    return None


def _read_gpio5(machine):
    """Read GPIO5 from the output data register."""
    raw = _read_u32(machine, GPIOA_ODR_ADDR)
    if raw is None:
        return None
    return bool(raw & ALARM_PIN_BIT)


def run_sensor_replay():
    base_dir = SCRIPT_DIR
    firmware_path = str(base_dir / "firmware" / "proximity_firmware.elf")
    config_path = os.environ.get(
        "PROXIMITY_TWIN_CONFIG_PATH", str(base_dir / "proximity_twin_config.yaml")
    )
    db_path = str(base_dir / "data" / "proximity.db")
    shm_path = "/tmp/labwired_proximity_imu"
    session_id = int(os.environ.get("PROX_SIM_SESSION_ID", "3"))
    source_provenance = os.environ.get("PROX_SIM_SOURCE_PROVENANCE", "undocumented_db_session")
    real_data = os.environ.get("PROX_SIM_REAL_DATA", "0") == "1"

    if not os.path.exists(firmware_path):
        print(f"\n[!] FAILED: Compiled firmware NOT FOUND at {firmware_path}")
        return

    if not os.path.exists(db_path):
        print(f"\n[!] FAILED: Proximity database NOT FOUND at {db_path}")
        return

    # 0. Load Session Data from DB
    print(f"[*] Connecting to database: {db_path}")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT description FROM sessions WHERE id = ?;", (session_id,))
    row = cur.fetchone()
    if not row:
        print(f"[!] FAILED: Session ID {session_id} not found in database.")
        conn.close()
        return
    session_name = row[0]

    cur.execute(
        "SELECT timestamp_ms, distance_mm FROM readings WHERE session_id = ? ORDER BY timestamp_ms;",
        (session_id,),
    )
    rows = cur.fetchall()
    conn.close()

    if not rows:
        print(f"[!] FAILED: No readings found for Session ID {session_id}.")
        return

    print(f"[*] Loaded Session {session_id} ({session_name}) containing {len(rows)} samples.")

    physics = _load_physics(config_path)
    noise = _load_noise(config_path)
    rng = np.random.default_rng(noise["seed"]) if noise is not None else None

    with otel.trace_span(
        "prox_sensor_replay_hil_run",
        {
            "run.id": "PROX-HIL-002",
            "domain": "ProximityAgent",
            "firmware.language": "rust",
            "firmware.path": firmware_path,
            "proof_boundary": "acknowledged_processing_nonzero_cycles",
            "real_data": real_data,
            "source.provenance": source_provenance,
            "session.id": session_id,
            "session.name": session_name,
            "samples.requested": len(rows),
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
            print("[*] Initializing LabWired Machine...")
            machine = labwired.Machine(firmware_path, config_path)

            # 3. Simulation Loop
            TIMEOUT_CYCLES = 2_000_000  # Max wait before assuming failure
            print("[*] Starting Cycle-Locked Replay...")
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
            gpio5_observable = True
            gpio_compare_path = os.environ.get("PROX_SIM_GPIO_COMPARE_JSON")
            gpio_compare_samples = []
            gpio_compare_true_count = 0
            gpio_compare_post_true_false_count = 0
            gpio_compare_seen_true = False

            for i, (t_ms, dist_mm) in enumerate(rows):
                dist_val = int(dist_mm)
                start_cycles = _cycle_count(machine, simulated_cycles)

                # 0. Physics: model measurement TOF before exposing data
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
                    machine.step(noise["drop_timeout_cycles"])
                    simulated_cycles += noise["drop_timeout_cycles"]
                    dropped_count += 1
                    otel.add_event(
                        "prox_hil_sample_dropped",
                        {
                            "sample.index": i,
                            "timestamp_ms": t_ms,
                            "noise_free_dist_mm": dist_val,
                            "noisy_dist_mm": noisy_dist,
                            "reason": "data_ready_withheld",
                        },
                    )
                    continue

                # 1. Update Registers
                # 0x01-0x02: DIST_H, DIST_L
                shm[0x01:0x03] = struct.pack(">H", noisy_dist & 0xFFFF)

                # 1b. Bit-flips on data bytes (post-write, pre-Data-Ready)
                if noise is not None and noise["bit_flip_probability_per_byte"] > 0:
                    addrs = (0x01, 0x02)
                    for addr in addrs:
                        if rng.random() < noise["bit_flip_probability_per_byte"]:
                            bit = int(rng.integers(0, 8))
                            shm[addr] = shm[addr] ^ (1 << bit)
                            bits_flipped_this_sample += 1
                    bit_flips_total += bits_flipped_this_sample

                # 0x00: STATUS (Set Data Ready bit 1)
                shm[0x00] = 0x02

                # 2. Advance MCU until sample is acknowledged
                wait_cycles = 0
                timed_out = False
                while shm[0x00] != 0:
                    machine.step(500)
                    wait_cycles += 500
                    simulated_cycles += 500
                    if wait_cycles > TIMEOUT_CYCLES:
                        timed_out = True
                        break

                if timed_out:
                    current_cycles = _cycle_count(machine, simulated_cycles)
                    if noise is not None:
                        dropped_count += 1
                        otel.add_event(
                            "prox_hil_sample_dropped",
                            {
                                "sample.index": i,
                                "timestamp_ms": t_ms,
                                "noise_free_dist_mm": dist_val,
                                "noisy_dist_mm": noisy_dist,
                                "mcu.cycles": current_cycles,
                                "reason": "ack_timeout",
                            },
                        )
                        shm[0x00] = 0x00
                        continue
                    otel.add_event(
                        "prox_hil_sample_timeout",
                        {
                            "sample.index": i,
                            "timestamp_ms": t_ms,
                            "distance.mm": dist_val,
                            "mcu.cycles": current_cycles,
                        },
                    )
                    print(f"\n[!] VALIDATION HUNG at Sample {i} (Distance: {dist_val}mm).")
                    sys.exit(1)

                end_cycles = _cycle_count(machine, simulated_cycles)
                cycles_taken = end_cycles - start_cycles
                cycle_deltas.append(cycles_taken)

                # 2b. Verify GPIO5 behavior
                gpio5_observed = None
                bsrr_raw = None
                bsrr_observed = None
                if gpio5_observable:
                    if gpio_compare_path:
                        bsrr_raw = _read_u32(machine, GPIOA_BSRR_ADDR)
                        bsrr_observed = _gpio5_from_bsrr(bsrr_raw)
                    gpio5_observed = _read_gpio5(machine)
                    if gpio5_observed is None:
                        if 0 < dist_val <= 330:
                            gpio5_observable = False
                    else:
                        # Rust firmware triggers if distance < 150mm
                        expected = dist_val < 150
                        if gpio5_observed == expected:
                            gpio5_correct += 1
                        elif gpio5_observed and not expected:
                            gpio5_false_positive += 1
                        else:
                            gpio5_false_negative += 1
                    capture_gpio_compare = False
                    if gpio_compare_path:
                        expected = dist_val < 150
                        if len(gpio_compare_samples) < 5:
                            capture_gpio_compare = True
                        elif expected and gpio_compare_true_count < 5:
                            capture_gpio_compare = True
                            gpio_compare_true_count += 1
                            gpio_compare_seen_true = True
                        elif (
                            gpio_compare_seen_true
                            and not expected
                            and gpio_compare_post_true_false_count < 5
                        ):
                            capture_gpio_compare = True
                            gpio_compare_post_true_false_count += 1
                    if capture_gpio_compare:
                        gpio_compare_samples.append(
                            {
                                "sample_index": i,
                                "distance_mm": dist_val,
                                "expected": dist_val < 150,
                                "odr": gpio5_observed,
                                "bsrr": bsrr_observed,
                                "odr_raw": _read_u32(machine, GPIOA_ODR_ADDR),
                                "bsrr_raw": bsrr_raw,
                            }
                        )

                # 3. Telemetry log every 50 samples, or on the last sample
                if i % 50 == 0 or i == len(rows) - 1:
                    printed_deltas[i] = cycles_taken
                    event_attrs = {
                        "sample.index": i,
                        "timestamp_ms": t_ms,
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
                        f"  [Sample {i:3d}] Timestamp: {t_ms:5d}ms | Distance: {dist_val:4d}mm | "
                        f"Processing Cycles: {cycles_taken:6,}"
                    )

            end_time = time.time()
            wall_clock_s = end_time - start_time
            nonzero_deltas = sum(1 for delta in cycle_deltas if delta > 0)

            otel.set_span_attribute("samples.injected", len(rows))
            otel.set_span_attribute("samples.acknowledged", len(cycle_deltas))
            otel.set_span_attribute("cycle_delta.nonzero_count", nonzero_deltas)
            if cycle_deltas:
                otel.set_span_attribute("cycle_delta.min", min(cycle_deltas))
                otel.set_span_attribute("cycle_delta.max", max(cycle_deltas))
                otel.set_span_attribute("cycle_delta.sample_0", cycle_deltas[0])
            otel.set_span_attribute("cycle_delta.printed_samples", str(printed_deltas))
            otel.set_span_attribute("wall_clock_s", round(wall_clock_s, 3))

            if noise is not None:
                otel.set_span_attribute("noise.bit_flips.total", bit_flips_total)
                otel.set_span_attribute("noise.samples.dropped", dropped_count)
                otel.set_span_attribute("noise.gpio5.observable", gpio5_observable)
                if gpio5_observable:
                    otel.set_span_attribute("noise.gpio5.correct", gpio5_correct)

            print("\n" + "=" * 50)
            print("REPLAY CO-SIMULATION COMPLETE")
            print("=" * 50)
            print(f"Total Samples Injected: {len(rows)}")
            print(f"Wall Clock Time:        {wall_clock_s:.2f}s")
            print(f"Alarm accuracy:         {gpio5_correct}/{len(cycle_deltas)} ({100.0 * gpio5_correct / len(cycle_deltas):.1f}%)")
            print("=" * 50)

            # Write JSON metrics
            output_json_path = os.environ.get("PROX_SIM_OUTPUT_JSON")
            if output_json_path:
                metrics = {
                    "samples_injected": len(rows),
                    "samples_acknowledged": len(cycle_deltas),
                    "source_provenance": source_provenance,
                    "real_data": real_data,
                    "session_id": session_id,
                    "session_name": session_name,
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

            if gpio_compare_path:
                try:
                    with open(gpio_compare_path, "w") as f:
                        json.dump(
                            {
                                "source": "sensor_replay_hil",
                                "gpioa_odr_addr": GPIOA_ODR_ADDR,
                                "gpioa_bsrr_addr": GPIOA_BSRR_ADDR,
                                "samples": gpio_compare_samples,
                            },
                            f,
                            indent=2,
                        )
                except OSError as e:
                    print(f"[!] Failed to write GPIO compare JSON: {e}")

        finally:
            shm.close()
            os.close(shm_fd)

    otel.shutdown_otel()


if __name__ == "__main__":
    run_sensor_replay()
