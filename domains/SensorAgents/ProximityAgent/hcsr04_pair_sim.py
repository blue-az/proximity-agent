"""Two-node HC-SR04 GPIO-protocol pair fixture.

Wraps two independent :class:`HCSR04GPIOSim` instances to model a paired-sensor
bench setup (node A + node B) at the GPIO-protocol level. Lets firmware-style
differential logic and (eventually) BLE-side capture pipelines be unit-tested
without hardware.

**Scope boundary.** This fixture composes two single-sensor models. It does
**not** simulate the acoustic face-off / transducer-pair degenerate regime
that produces the bench-observed close-approach effect (see
``CLINICAL_IP_WAR_CHEST.md`` Section 5 and ``docs/domain_runs/PROX-BENCH-002``).
Each node's reading here is whatever distance the caller assigns to it. To
mimic the close-approach phenomenon empirically, the caller sets both nodes'
``distance_mm`` to small, similar values; to mimic the baseline-far phase, the
caller sets them to different larger values. The fixture intentionally does
not bake the acoustic physics in — that work is bench-derived and lives in
the physical-test ledger, not in this protocol-layer model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, NamedTuple

from domains.SensorAgents.ProximityAgent.hcsr04_gpio_sim import (
    DEFAULT_SPEED_OF_SOUND_M_PER_S,
    DEFAULT_TIMEOUT_US,
    MIN_TRIGGER_HIGH_US,
    HCSR04GPIOSim,
    distance_mm_from_pulse_width_us,
)


DEFAULT_SAMPLE_PERIOD_US = 60_000.0
"""HC-SR04 datasheet recommends ≥ 60 ms between triggers; matches Arduino sketches."""


class PairReading(NamedTuple):
    """One sample from the paired bench: node A and node B distance, plus delta."""

    a_mm: float | None
    b_mm: float | None

    @property
    def differential_mm(self) -> float | None:
        """`a_mm - b_mm`, or ``None`` if either reading timed out."""

        if self.a_mm is None or self.b_mm is None:
            return None
        return self.a_mm - self.b_mm


@dataclass
class PairedHCSR04Sim:
    """Two HC-SR04 GPIO-protocol sims wired into a paired bench fixture."""

    node_a: HCSR04GPIOSim
    node_b: HCSR04GPIOSim
    sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US

    def __post_init__(self) -> None:
        if self.sample_period_us <= 0:
            raise ValueError("sample_period_us must be positive")

    @classmethod
    def from_distances(
        cls,
        a_mm: float | None,
        b_mm: float | None,
        *,
        speed_of_sound_m_per_s: float = DEFAULT_SPEED_OF_SOUND_M_PER_S,
        sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US,
    ) -> "PairedHCSR04Sim":
        return cls(
            node_a=HCSR04GPIOSim(
                distance_mm=a_mm,
                speed_of_sound_m_per_s=speed_of_sound_m_per_s,
            ),
            node_b=HCSR04GPIOSim(
                distance_mm=b_mm,
                speed_of_sound_m_per_s=speed_of_sound_m_per_s,
            ),
            sample_period_us=sample_period_us,
        )

    def set_distances(
        self, a_mm: float | None, b_mm: float | None
    ) -> None:
        self.node_a.set_distance_mm(a_mm)
        self.node_b.set_distance_mm(b_mm)

    def read_pair(
        self,
        time_us: float = 0.0,
        *,
        trigger_high_us: float = MIN_TRIGGER_HIGH_US,
        timeout_us: float = DEFAULT_TIMEOUT_US,
    ) -> PairReading:
        """Trigger and read both sensors sequentially; return ``(A, B)``."""

        a_mm = self._fire_and_decode(
            self.node_a,
            time_us,
            trigger_high_us=trigger_high_us,
            timeout_us=timeout_us,
        )
        b_time = time_us + self.sample_period_us / 2.0
        b_mm = self._fire_and_decode(
            self.node_b,
            b_time,
            trigger_high_us=trigger_high_us,
            timeout_us=timeout_us,
        )
        return PairReading(a_mm=a_mm, b_mm=b_mm)

    @staticmethod
    def _fire_and_decode(
        sim: HCSR04GPIOSim,
        time_us: float,
        *,
        trigger_high_us: float,
        timeout_us: float,
    ) -> float | None:
        sim.drive_trigger(True, time_us)
        sim.drive_trigger(False, time_us + trigger_high_us)
        width_us = sim.pulse_in_high(
            time_us + trigger_high_us, timeout_us=timeout_us
        )
        if width_us is None:
            return None
        return distance_mm_from_pulse_width_us(
            width_us,
            speed_of_sound_m_per_s=sim.speed_of_sound_m_per_s,
        )


def sweep_pair_distances(
    records: Iterable[tuple[float | None, float | None, str]],
    *,
    sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US,
    speed_of_sound_m_per_s: float = DEFAULT_SPEED_OF_SOUND_M_PER_S,
) -> list[dict[str, object]]:
    """Run a phase-labeled distance sequence; return CSV-style trace rows.

    Each input record is ``(a_mm, b_mm, phase_label)``. Output rows mirror the
    planned PROX-BENCH-003 BLE capture CSV format so downstream analysis can
    run unchanged against either simulated or bench-captured traces:

    ``sample, time_us, phase, a_mm, b_mm, diff_mm``
    """

    rows: list[dict[str, object]] = []
    pair = PairedHCSR04Sim.from_distances(
        a_mm=None,
        b_mm=None,
        speed_of_sound_m_per_s=speed_of_sound_m_per_s,
        sample_period_us=sample_period_us,
    )
    time_us = 0.0
    for idx, (a_mm, b_mm, phase) in enumerate(records):
        pair.set_distances(a_mm, b_mm)
        reading = pair.read_pair(time_us=time_us)
        rows.append(
            {
                "sample": idx,
                "time_us": time_us,
                "phase": phase,
                "a_mm": "" if reading.a_mm is None else reading.a_mm,
                "b_mm": "" if reading.b_mm is None else reading.b_mm,
                "diff_mm": (
                    "" if reading.differential_mm is None else reading.differential_mm
                ),
            }
        )
        time_us += sample_period_us
    return rows
