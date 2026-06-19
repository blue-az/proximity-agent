"""GPIO-level HC-SR04 protocol simulator.

This module models the electrical protocol boundary of a single HC-SR04:
firmware drives TRIG, the sensor drives ECHO high for a time proportional to
round-trip acoustic time-of-flight. It deliberately does not model the
two-sensor face-off acoustic regime; that remains bench-derived physics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


DEFAULT_SPEED_OF_SOUND_M_PER_S = 343.0
DEFAULT_ECHO_START_DELAY_US = 200.0
DEFAULT_TIMEOUT_US = 30_000.0
MIN_TRIGGER_HIGH_US = 10.0


def pulse_width_us_for_distance_mm(
    distance_mm: float,
    *,
    speed_of_sound_m_per_s: float = DEFAULT_SPEED_OF_SOUND_M_PER_S,
) -> float:
    """Return HC-SR04 echo pulse width for a one-way target distance."""

    if distance_mm < 0:
        raise ValueError("distance_mm must be non-negative")
    if speed_of_sound_m_per_s <= 0:
        raise ValueError("speed_of_sound_m_per_s must be positive")

    round_trip_m = 2.0 * distance_mm / 1000.0
    return round_trip_m / speed_of_sound_m_per_s * 1_000_000.0


def distance_mm_from_pulse_width_us(
    pulse_width_us: float,
    *,
    speed_of_sound_m_per_s: float = DEFAULT_SPEED_OF_SOUND_M_PER_S,
) -> float:
    """Return one-way target distance represented by an HC-SR04 echo pulse."""

    if pulse_width_us < 0:
        raise ValueError("pulse_width_us must be non-negative")
    if speed_of_sound_m_per_s <= 0:
        raise ValueError("speed_of_sound_m_per_s must be positive")

    round_trip_m = pulse_width_us / 1_000_000.0 * speed_of_sound_m_per_s
    return round_trip_m * 1000.0 / 2.0


@dataclass(frozen=True)
class EchoPulse:
    """Scheduled ECHO pulse emitted by the virtual HC-SR04."""

    start_us: float
    end_us: float
    distance_mm: float

    @property
    def width_us(self) -> float:
        return self.end_us - self.start_us

    def contains(self, time_us: float) -> bool:
        return self.start_us <= time_us < self.end_us


@dataclass
class HCSR04GPIOSim:
    """Stateful TRIG/ECHO model for one HC-SR04 sensor."""

    distance_mm: float | None
    speed_of_sound_m_per_s: float = DEFAULT_SPEED_OF_SOUND_M_PER_S
    echo_start_delay_us: float = DEFAULT_ECHO_START_DELAY_US
    min_trigger_high_us: float = MIN_TRIGGER_HIGH_US

    _trigger_high_since_us: float | None = None
    _pending_pulses: list[EchoPulse] | None = None

    def __post_init__(self) -> None:
        if self.distance_mm is not None and self.distance_mm < 0:
            raise ValueError("distance_mm must be non-negative or None")
        if self.speed_of_sound_m_per_s <= 0:
            raise ValueError("speed_of_sound_m_per_s must be positive")
        if self.echo_start_delay_us < 0:
            raise ValueError("echo_start_delay_us must be non-negative")
        if self.min_trigger_high_us <= 0:
            raise ValueError("min_trigger_high_us must be positive")
        self._pending_pulses = []

    @property
    def pending_pulses(self) -> tuple[EchoPulse, ...]:
        return tuple(self._pending_pulses or [])

    def set_distance_mm(self, distance_mm: float | None) -> None:
        if distance_mm is not None and distance_mm < 0:
            raise ValueError("distance_mm must be non-negative or None")
        self.distance_mm = distance_mm

    def drive_trigger(self, high: bool, time_us: float) -> EchoPulse | None:
        """Drive TRIG and schedule an ECHO pulse on a valid falling edge.

        Returns the scheduled pulse when a valid trigger completes. If the
        trigger high time is too short, or `distance_mm` is None, returns None.
        """

        if high:
            if self._trigger_high_since_us is None:
                self._trigger_high_since_us = time_us
            return None

        if self._trigger_high_since_us is None:
            return None

        high_width_us = time_us - self._trigger_high_since_us
        self._trigger_high_since_us = None
        if high_width_us < self.min_trigger_high_us or self.distance_mm is None:
            return None

        echo_start_us = time_us + self.echo_start_delay_us
        width_us = pulse_width_us_for_distance_mm(
            self.distance_mm,
            speed_of_sound_m_per_s=self.speed_of_sound_m_per_s,
        )
        pulse = EchoPulse(
            start_us=echo_start_us,
            end_us=echo_start_us + width_us,
            distance_mm=self.distance_mm,
        )
        self._pending_pulses.append(pulse)
        return pulse

    def echo_high_at(self, time_us: float) -> bool:
        return any(pulse.contains(time_us) for pulse in self._pending_pulses or [])

    def pulse_in_high(
        self,
        start_time_us: float,
        *,
        timeout_us: float = DEFAULT_TIMEOUT_US,
        poll_step_us: float = 1.0,
    ) -> float | None:
        """Emulate Arduino `pulseIn(ECHO, HIGH, timeout)` for scheduled pulses."""

        if timeout_us < 0:
            raise ValueError("timeout_us must be non-negative")
        if poll_step_us <= 0:
            raise ValueError("poll_step_us must be positive")

        deadline_us = start_time_us + timeout_us
        time_us = start_time_us
        while time_us <= deadline_us:
            pulse = self._active_pulse_at(time_us)
            if pulse is not None:
                return pulse.width_us
            time_us += poll_step_us
        return None

    def _active_pulse_at(self, time_us: float) -> EchoPulse | None:
        for pulse in self._pending_pulses or []:
            if pulse.contains(time_us):
                return pulse
        return None


def simulate_single_read(
    distance_mm: float | None,
    *,
    trigger_high_us: float = MIN_TRIGGER_HIGH_US,
    timeout_us: float = DEFAULT_TIMEOUT_US,
    speed_of_sound_m_per_s: float = DEFAULT_SPEED_OF_SOUND_M_PER_S,
) -> float | None:
    """Run one trigger/read cycle and return decoded distance in mm."""

    sim = HCSR04GPIOSim(
        distance_mm=distance_mm,
        speed_of_sound_m_per_s=speed_of_sound_m_per_s,
    )
    sim.drive_trigger(True, 0.0)
    sim.drive_trigger(False, trigger_high_us)
    width_us = sim.pulse_in_high(trigger_high_us, timeout_us=timeout_us)
    if width_us is None:
        return None
    return distance_mm_from_pulse_width_us(
        width_us,
        speed_of_sound_m_per_s=speed_of_sound_m_per_s,
    )


def render_trace_rows(
    distances_mm: Iterable[float | None],
    *,
    sample_period_us: float = 60_000.0,
) -> list[dict[str, float | int | str]]:
    """Render a compact protocol trace for documentation or CSV export."""

    rows: list[dict[str, float | int | str]] = []
    time_us = 0.0
    sim = HCSR04GPIOSim(distance_mm=None)

    for idx, distance_mm in enumerate(distances_mm):
        sim.set_distance_mm(distance_mm)
        sim.drive_trigger(True, time_us)
        pulse = sim.drive_trigger(False, time_us + MIN_TRIGGER_HIGH_US)
        if pulse is None:
            rows.append(
                {
                    "sample": idx,
                    "trigger_start_us": time_us,
                    "trigger_width_us": MIN_TRIGGER_HIGH_US,
                    "echo_start_us": "",
                    "echo_width_us": "",
                    "distance_mm": "" if distance_mm is None else distance_mm,
                    "status": "timeout",
                }
            )
        else:
            rows.append(
                {
                    "sample": idx,
                    "trigger_start_us": time_us,
                    "trigger_width_us": MIN_TRIGGER_HIGH_US,
                    "echo_start_us": pulse.start_us,
                    "echo_width_us": pulse.width_us,
                    "distance_mm": pulse.distance_mm,
                    "status": "echo",
                }
            )
        time_us += sample_period_us

    return rows
