"""Laptop-side PROX-BENCH-003 capture pipeline.

This module writes the future paired-node BLE capture CSV shape from a
software-only source:

    sample,time_us,phase,a_mm,b_mm,diff_mm

The default ``--source sim`` path generates deterministic capture files for
tests and dry runs. The ``--source ble`` path uses the same CSV writer against
two real BLE nodes.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence, TextIO

from domains.SensorAgents.ProximityAgent.hcsr04_pair_sim import (
    DEFAULT_SAMPLE_PERIOD_US,
    PairReading,
    PairedHCSR04Sim,
)


CSV_HEADER = ["sample", "time_us", "phase", "a_mm", "b_mm", "diff_mm"]

BASELINE_FAR = "baseline_far"
CLOSE_APPROACH = "close_approach"
RETURN_FAR = "return_far"


# ---------------------------------------------------------------------------
# BLE wire-format contract (firmware ↔ laptop)
# ---------------------------------------------------------------------------
# Canonical UUIDs and device-name prefix used by both
# ``hcsr04_ble_peripheral.ino`` on the nRF52840 nodes and
# :class:`BLECaptureSource` here. Changing them requires updating both sides.
PROX_BLE_SERVICE_UUID = "7b86e0b5-c1e4-4f60-9c2b-3a1d7e5f0001"
PROX_BLE_DISTANCE_CHAR_UUID = "7b86e0b5-c1e4-4f60-9c2b-3a1d7e5f0002"
PROX_BLE_DEVICE_NAME_PREFIX = "ProxBench003-"  # full name: ProxBench003-A / -B


@dataclass(frozen=True)
class PhaseStep:
    """One scripted operator phase for the sim-backed capture source."""

    phase: str
    samples: int
    a_mm: float | None
    b_mm: float | None

    def __post_init__(self) -> None:
        if self.samples <= 0:
            raise ValueError("samples must be positive")


DEFAULT_SIM_SCRIPT = (
    PhaseStep(BASELINE_FAR, samples=5, a_mm=800.0, b_mm=750.0),
    PhaseStep(CLOSE_APPROACH, samples=5, a_mm=50.0, b_mm=50.0),
    PhaseStep(RETURN_FAR, samples=5, a_mm=800.0, b_mm=750.0),
)


@dataclass(frozen=True)
class SourceSample:
    """One phase-labeled paired distance sample from a capture source."""

    phase: str
    reading: PairReading


class CaptureSource(ABC):
    """Async source for phase-labeled paired distance samples."""

    @abstractmethod
    async def read_sample(self) -> SourceSample:
        """Return the next sample."""


class SimCaptureSource(CaptureSource):
    """Deterministic source backed by :class:`PairedHCSR04Sim`."""

    def __init__(
        self,
        script: Sequence[PhaseStep] = DEFAULT_SIM_SCRIPT,
        *,
        sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US,
    ) -> None:
        if not script:
            raise ValueError("script must contain at least one phase step")
        self._script = tuple(script)
        self._sample_period_us = sample_period_us
        self._sim = PairedHCSR04Sim.from_distances(
            a_mm=None,
            b_mm=None,
            sample_period_us=sample_period_us,
        )
        self._expanded_steps = tuple(_expand_script(self._script))
        self._index = 0

    @property
    def sample_period_us(self) -> float:
        return self._sample_period_us

    @property
    def sample_count(self) -> int:
        return len(self._expanded_steps)

    async def read_sample(self) -> SourceSample:
        if self._index >= len(self._expanded_steps):
            raise StopAsyncIteration("sim capture script exhausted")

        phase, a_mm, b_mm = self._expanded_steps[self._index]
        time_us = self._index * self._sample_period_us
        self._sim.set_distances(a_mm, b_mm)
        reading = self._sim.read_pair(time_us=time_us)
        self._index += 1
        return SourceSample(phase=phase, reading=reading)


@dataclass(frozen=True)
class CaptureRow:
    sample: int
    time_us: float
    phase: str
    a_mm: float | None
    b_mm: float | None

    @property
    def diff_mm(self) -> float | None:
        if self.a_mm is None or self.b_mm is None:
            return None
        return self.a_mm - self.b_mm

    def as_csv_row(self) -> list[str]:
        return [
            str(self.sample),
            f"{self.time_us:.0f}",
            self.phase,
            _format_mm(self.a_mm),
            _format_mm(self.b_mm),
            _format_mm(self.diff_mm),
        ]


async def run_capture(
    source: CaptureSource,
    *,
    output: TextIO,
    num_samples: int,
    sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US,
    sleep_between_samples: bool = False,
) -> list[CaptureRow]:
    """Capture ``num_samples`` rows from ``source`` and write CSV to ``output``.

    If ``sleep_between_samples`` is True, pauses for ``sample_period_us`` between
    iterations to match real-time pacing.
    """

    writer = csv.writer(output)
    writer.writerow(CSV_HEADER)

    rows: list[CaptureRow] = []
    for sample_idx in range(num_samples):
        sample = await source.read_sample()
        row = CaptureRow(
            sample=sample_idx,
            time_us=sample_idx * sample_period_us,
            phase=sample.phase,
            a_mm=sample.reading.a_mm,
            b_mm=sample.reading.b_mm,
        )
        writer.writerow(row.as_csv_row())
        rows.append(row)

        if sleep_between_samples and sample_idx < num_samples - 1:
            await asyncio.sleep(sample_period_us / 1_000_000.0)
    return rows


def write_capture_csv(
    output_path: str | Path,
    *,
    source_mode: str = "sim",
    script: Sequence[PhaseStep] = DEFAULT_SIM_SCRIPT,
    sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US,
) -> list[CaptureRow]:
    """Generate a PROX-BENCH-003-shaped CSV capture file.

    ``source_mode`` is intentionally limited to ``sim`` for this software-only
    pass. A BLE source can be added behind the same ``CaptureSource`` interface
    once the hardware path is ready.
    """

    if source_mode != "sim":
        raise ValueError("only source_mode='sim' is implemented")

    source = SimCaptureSource(script=script, sample_period_us=sample_period_us)
    output_path = Path(output_path)
    with output_path.open("w", newline="") as output:
        return asyncio.run(
            run_capture(
                source,
                output=output,
                num_samples=source.sample_count,
                sample_period_us=sample_period_us,
            )
        )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate a PROX-BENCH-003 paired-distance capture CSV."
    )
    parser.add_argument("--source", choices=("sim", "ble"), default="sim")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--samples-per-phase", type=int, default=5)
    parser.add_argument(
        "--num-samples",
        type=int,
        default=300,
        help="Number of BLE samples to capture when --source ble is used",
    )
    parser.add_argument(
        "--sample-period-us",
        type=float,
        default=DEFAULT_SAMPLE_PERIOD_US,
    )
    parser.add_argument("--node-a", help="BLE address of node A (required for --source ble)")
    parser.add_argument("--node-b", help="BLE address of node B (required for --source ble)")
    parser.add_argument(
        "--phase-file",
        type=Path,
        help="Optional operator-controlled phase label file for --source ble",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    if args.source == "ble" and (not args.node_a or not args.node_b):
        print("Error: --node-a and --node-b are required when --source ble is used.")
        return 1

    script = (
        PhaseStep(BASELINE_FAR, args.samples_per_phase, 800.0, 750.0),
        PhaseStep(CLOSE_APPROACH, args.samples_per_phase, 50.0, 50.0),
        PhaseStep(RETURN_FAR, args.samples_per_phase, 800.0, 750.0),
    )

    if args.source == "sim":
        write_capture_csv(
            args.output,
            source_mode=args.source,
            script=script,
            sample_period_us=args.sample_period_us,
        )
    else:
        phase_controller = PhaseController(control_path=args.phase_file)
        source = BLECaptureSource(
            args.node_a,
            args.node_b,
            a_char_uuid=PROX_BLE_DISTANCE_CHAR_UUID,
            b_char_uuid=PROX_BLE_DISTANCE_CHAR_UUID,
            phase_controller=phase_controller,
        )

        async def _do_ble_capture():
            await source.connect()
            try:
                with args.output.open("w", newline="") as output:
                    await run_capture(
                        source,
                        output=output,
                        num_samples=args.num_samples,
                        sample_period_us=args.sample_period_us,
                        sleep_between_samples=True,
                    )
            finally:
                await source.aclose()

        asyncio.run(_do_ble_capture())

    return 0


def _expand_script(
    script: Iterable[PhaseStep],
) -> Iterable[tuple[str, float | None, float | None]]:
    for step in script:
        for _ in range(step.samples):
            yield step.phase, step.a_mm, step.b_mm


def _format_mm(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:.1f}"


# ---------------------------------------------------------------------------
# Runtime-controlled phase switching
# ---------------------------------------------------------------------------
#
# The scripted SimCaptureSource above is useful for generating deterministic
# representative CSVs. The bench session needs the *opposite*: a source where
# the phase label is chosen at runtime by the operator (e.g. by writing
# "close_approach" into a small file while distances vary live). The
# PhaseController + LivePhaseSimCaptureSource pair below covers that case,
# without duplicating the rest of the capture pipeline.


@dataclass
class PhaseController:
    """Tracks the current phase label from a small operator-controlled file.

    The control file holds a single phase label as text. The operator
    switches phase mid-capture by writing a new value (``echo close_approach
    > phase.txt``). The controller caches the last seen non-empty value;
    missing file or empty file falls back to the cached label, which is
    initialised to ``default``.

    A capture source consults :meth:`current` once per sample; this is what
    populates the ``phase`` column when the source is hooked up to live
    operator control (vs. the scripted ``PhaseStep`` sequence used by
    :class:`SimCaptureSource`).
    """

    control_path: Path | None
    default: str = BASELINE_FAR
    _last_seen_mtime: float = field(default=0.0, init=False)
    _cached_label: str = field(default="", init=False)

    def __post_init__(self) -> None:
        self._cached_label = self.default

    def current(self) -> str:
        if self.control_path is None:
            return self._cached_label
        try:
            stat = self.control_path.stat()
        except FileNotFoundError:
            return self._cached_label
        if stat.st_mtime == self._last_seen_mtime:
            return self._cached_label
        try:
            raw = self.control_path.read_text().strip()
        except OSError:
            return self._cached_label
        self._last_seen_mtime = stat.st_mtime
        if raw:
            self._cached_label = raw
        return self._cached_label


class LivePhaseSimCaptureSource(CaptureSource):
    """Sim source with runtime operator-controlled phase + distances.

    Complements :class:`SimCaptureSource`. Where that one consumes a
    pre-scripted ``PhaseStep`` sequence, this one reads the current phase
    label from a :class:`PhaseController` and uses whatever paired distances
    are currently set on the wrapped sim. The operator (or a test harness)
    drives both the phase and the distances independently.

    Intended for testing the runtime-phase-control wiring without hardware,
    and for any sim-driven bench dry-run that wants to mimic the
    BLECaptureSource interaction pattern (phase from controller, distances
    from somewhere external) rather than playing a fixed script.
    """

    def __init__(
        self,
        phase_controller: PhaseController,
        *,
        initial_a_mm: float | None = None,
        initial_b_mm: float | None = None,
        sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US,
    ) -> None:
        self._phase_controller = phase_controller
        self._sim = PairedHCSR04Sim.from_distances(
            a_mm=initial_a_mm,
            b_mm=initial_b_mm,
            sample_period_us=sample_period_us,
        )
        self._sample_period_us = sample_period_us
        self._time_us = 0.0

    @property
    def sample_period_us(self) -> float:
        return self._sample_period_us

    def set_distances(self, a_mm: float | None, b_mm: float | None) -> None:
        self._sim.set_distances(a_mm, b_mm)

    async def read_sample(self) -> SourceSample:
        reading = self._sim.read_pair(time_us=self._time_us)
        self._time_us += self._sample_period_us
        return SourceSample(
            phase=self._phase_controller.current(),
            reading=reading,
        )


# ---------------------------------------------------------------------------
# BLE source (real-hardware skeleton)
# ---------------------------------------------------------------------------
#
# Not exercised by the unit tests below: BLE behaviour depends on the host
# stack (BlueZ on Linux, IOBluetooth on macOS) and on firmware not yet
# written for the body-worn nodes. The class exists so the run_capture loop
# has a concrete drop-in target once those land. The wire-format decoder is
# testable independently.


def _decode_distance_mm(data: bytes) -> float | None:
    """Decode a BLE distance characteristic payload to a value in mm.

    Wire format (placeholder until the nRF52840 firmware contract is
    finalised): little-endian int32 millimetres, with negative values as
    the timeout / no-echo sentinel. Payloads shorter than 4 bytes are
    treated as no-reading.
    """

    if len(data) < 4:
        return None
    value = int.from_bytes(bytes(data[:4]), byteorder="little", signed=True)
    if value < 0:
        return None
    return float(value)


class BLECaptureSource(CaptureSource):
    """BLE-backed source. Real-hardware skeleton; requires ``bleak``.

    Two peripherals (one per body-worn node) each expose a distance
    characteristic. The capture loop subscribes to both on connect and
    pairs the latest reading from each on every sample. Phase is read from
    an optional :class:`PhaseController` (defaults to ``baseline_far``).

    ``bleak`` is imported lazily inside :meth:`connect`; the module remains
    importable on hosts without a BLE stack so unit tests can exercise the
    wire-format decoder and pre-connect state independently.
    """

    def __init__(
        self,
        node_a_address: str,
        node_b_address: str,
        *,
        a_char_uuid: str,
        b_char_uuid: str,
        phase_controller: PhaseController | None = None,
    ) -> None:
        self.node_a_address = node_a_address
        self.node_b_address = node_b_address
        self.a_char_uuid = a_char_uuid
        self.b_char_uuid = b_char_uuid
        self._phase_controller = phase_controller
        self._latest_a_mm: float | None = None
        self._latest_b_mm: float | None = None
        self._clients: list = []

    async def connect(self) -> None:
        try:
            from bleak import BleakClient  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "BLECaptureSource requires the 'bleak' package; install with"
                " 'pipx install bleak' or add it to the project venv."
            ) from exc

        client_a = BleakClient(self.node_a_address)
        client_b = BleakClient(self.node_b_address)
        await client_a.connect()
        await client_b.connect()

        def _on_a(_handle, data: bytearray) -> None:
            self._latest_a_mm = _decode_distance_mm(data)

        def _on_b(_handle, data: bytearray) -> None:
            self._latest_b_mm = _decode_distance_mm(data)

        await client_a.start_notify(self.a_char_uuid, _on_a)
        await client_b.start_notify(self.b_char_uuid, _on_b)
        self._clients = [client_a, client_b]

    async def read_sample(self) -> SourceSample:
        phase = (
            self._phase_controller.current()
            if self._phase_controller is not None
            else BASELINE_FAR
        )
        reading = PairReading(a_mm=self._latest_a_mm, b_mm=self._latest_b_mm)
        return SourceSample(phase=phase, reading=reading)

    async def aclose(self) -> None:
        for client in self._clients:
            try:
                await client.disconnect()
            except Exception:
                pass
        self._clients = []


if __name__ == "__main__":
    raise SystemExit(main())
