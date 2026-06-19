"""PROX-BENCH-003 Single-Sensor Concept Proof.

Demonstrates the proximity detection logic using a single physical 
Teyleten node (Node A). 

Usage:
    python -m domains.SensorAgents.ProximityAgent.prox_concept_proof \
        --port /dev/ttyACM1 --threshold 200
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Sequence

class SingleSensorSource:
    """Reads live Serial data from a single Proximity Node."""

    def __init__(self, port: str) -> None:
        self.port = port
        self._latest_mm: float | None = None
        self._latest_echo_us: float | None = None
        self._serial = None

    async def connect(self) -> None:
        import serial
        self._serial = serial.Serial(self.port, 115200, timeout=0.1)
        self._serial.reset_input_buffer()
        print(f"Opened {self.port} at 115200 baud.")

    def flush(self) -> None:
        if self._serial:
            self._serial.reset_input_buffer()
            self._latest_mm = None
            self._latest_echo_us = None

    async def update(self):
        """Read from serial buffer non-blockingly, keeping only the freshest data."""
        if not self._serial:
            return
        
        # Aggressively drain the buffer to find the latest valid line
        try:
            if self._serial.in_waiting == 0:
                return
            data = self._serial.read(self._serial.in_waiting)
        except Exception:
            return
            
        if not data:
            return
        
        # Decode and find the last complete line
        try:
            lines = data.decode('utf-8', errors='ignore').strip().split('\n')
            if not lines:
                return
            
            # Look at the very last complete line
            last_line = lines[-1].strip()
            parts = last_line.split(',')
            
            if len(parts) == 3:
                self._latest_echo_us = float(parts[1])
                self._latest_mm = float(parts[2])
            elif len(parts) == 5:
                # Dual-pin format: t_ms,echo_22_us,dist_22_mm,echo_24_us,dist_24_mm
                d22 = float(parts[2])
                d24 = float(parts[4])
                e22 = float(parts[1])
                e24 = float(parts[3])
                if d22 != -1.0:
                    self._latest_echo_us = e22
                    self._latest_mm = d22
                elif d24 != -1.0:
                    self._latest_echo_us = e24
                    self._latest_mm = d24
                else:
                    self._latest_echo_us = max(e22, e24)
                    self._latest_mm = -1.0
            elif len(parts) >= 3:
                # Mega: parts[1] is A_self_us pulse-width, parts[2] is A_self_cm
                self._latest_echo_us = float(parts[1])
                self._latest_mm = float(parts[2]) * 10.0

        except (ValueError, IndexError):
            pass

    @property
    def distance(self) -> float | None:
        return self._latest_mm

    @property
    def echo_us(self) -> float | None:
        return self._latest_echo_us

    def close(self) -> None:
        if self._serial:
            self._serial.close()


async def run_live_demo(port: str, threshold: float):
    source = SingleSensorSource(port)
    await source.connect()
    
    print("\n[STEP 1/2] PRE-FLIGHT HARDWARE CHECK")
    print("--------------------------------------------------")
    print("Verifying transducer is alive (pulse-width jitter check)...")

    # Gate on pulse-width variance, not distance variance: a healthy ultrasonic
    # transducer pointed at a static reflector still shows µs-level jitter on
    # echo_us; a dead transducer or stuck channel does not. Distance-variance
    # gating misclassifies a working sensor on a stationary target as failed.
    # See docs/GEMINI_FAILURE_MODES.md entry #16.
    echo_samples: list[float] = []
    verified = False
    for _ in range(100):  # ~5 seconds at 50ms cadence
        await source.update()
        echo = source.echo_us
        dist = source.distance
        if echo is not None:
            echo_samples.append(echo)
            if len(echo_samples) >= 2 and (max(echo_samples) - min(echo_samples)) > 0:
                dist_str = f"{dist:.0f}mm" if dist is not None else "n/a"
                print(
                    f"\n>>> HARDWARE VERIFIED: pulse-width jitter "
                    f"{min(echo_samples):.0f}-{max(echo_samples):.0f}µs "
                    f"(Distance: {dist_str})"
                )
                verified = True
                break

        dist_display = f"{dist:4.0f}" if dist is not None else " ??? "
        echo_display = f"{echo:5.0f}" if echo is not None else "  ??? "
        sys.stdout.write(
            f"\rMonitoring pulse-width... echo={echo_display}µs dist={dist_display}mm   "
        )
        sys.stdout.flush()
        await asyncio.sleep(0.05)

    if not verified:
        if not echo_samples:
            state = "NO DATA / TIMEOUT"
        else:
            state = (
                f"echo_us stuck at {echo_samples[0]:.0f}µs "
                f"across {len(echo_samples)} samples"
            )
        print(f"\n\nERROR: HARDWARE STUCK or NO DATA ({state}).")
        if echo_samples and echo_samples[0] == 0.0:
            print(">>> DIAGNOSTIC: echo_us is stuck at 0.0µs. This indicates the HC-SR04 (HR) sensor is either UNPOWERED or OUT OF RANGE / POINTING AT EMPTY AIR.")
            print("    Please check:")
            print("    1. The sensor's VCC is connected to a 5V source (external USB or VBUS) and GND is connected to ground.")
            print("    2. The sensor is pointing directly at a flat target within 1-2 meters (e.g. your hand or a wall).")
            print("    3. The Echo pin divider midpoint is wired to the correct pin (silkscreen 022 or 024) and the board has been reset.")
        else:
            print("A live transducer shows µs-level jitter even on a static target.")
        print("Check HC-SR04 wiring, power, and that the TRIG/ECHO pins are connected.")
        source.close()
        return



    print("\n[STEP 2/2] LIVE PROXIMITY DEMO (Threshold: {}mm)".format(threshold))
    print("--------------------------------------------------")
    print("Move your hand toward the sensor to trigger detection.")
    print("Press Ctrl+C to stop.")
    
    try:
        while True:
            await source.update()
            dist = source.distance
            
            if dist is None:
                status = "WAITING... "
            elif dist <= threshold:
                status = ">>> DETECTED! <<<"
            else:
                status = "Searching...   "
            
            dist_str = f"{dist:4.0f}mm" if dist is not None else "TIMEOUT"
            sys.stdout.write(f"\rStatus: {status} | Distance: {dist_str}   ")
            sys.stdout.flush()
            await asyncio.sleep(0.05)
            
    except KeyboardInterrupt:
        print("\nDemo stopped by user.")
    finally:
        source.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PROX-BENCH-003 Single-Sensor Demo")
    parser.add_argument("--port", default="/dev/ttyACM1", help="Serial port of Node A")
    parser.add_argument("--threshold", type=float, default=200.0, help="Detection threshold in mm")
    args = parser.parse_args(argv)

    asyncio.run(run_live_demo(args.port, args.threshold))
    return 0


if __name__ == "__main__":
    sys.exit(main())
