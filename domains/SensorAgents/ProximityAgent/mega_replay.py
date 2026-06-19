"""Mega-format replay harness for the working HC-SR04 bench.

Emits text matching the exact serial output of:

- ``firmware/arduino/hcsr04_firstlight/hcsr04_firstlight.ino`` (single sensor)
- ``firmware/arduino/hcsr04_cp003/hcsr04_cp003.ino`` (two sensors, alternating)

The harness wraps the protocol-level sims in ``hcsr04_gpio_sim.py`` and
``hcsr04_pair_sim.py`` so a sequence of known target distances produces
text indistinguishable from an actual ``arduino-cli monitor`` capture
against the working Mega + HC-SR04 bench. The working circuit is the
ground truth; this harness mirrors it.

Scope boundary (per operator constraint, 2026-05-17):
- No nRF52840, no BLE, no Adafruit DFU, no hardware changes.
- No simulation of the two-sensor face-off acoustic degeneracy.
- The "two-sensor wall" case is two independent sensors pointed at the
  same wall from slightly different positions; each reads a clean
  distance to the wall, the differential is stable and non-zero.
"""

from __future__ import annotations

from typing import Iterable, Iterator

from domains.SensorAgents.ProximityAgent.hcsr04_gpio_sim import (
    DEFAULT_SPEED_OF_SOUND_M_PER_S,
    pulse_width_us_for_distance_mm,
)


FIRSTLIGHT_TIMEOUT_LINE = "out of range / no echo"
CP003_HEADER_LINE = "t_ms,A_us,A_cm,B_us,B_cm"


def _duration_us_for_cm(
    distance_cm: float,
    *,
    speed_of_sound_m_per_s: float = DEFAULT_SPEED_OF_SOUND_M_PER_S,
) -> int:
    """Return integer-microsecond pulse width for a cm distance.

    Arduino's ``pulseIn`` returns ``unsigned long`` microseconds; this
    function truncates to int to match what the real bench prints.
    """

    width_us = pulse_width_us_for_distance_mm(
        distance_cm * 10.0,
        speed_of_sound_m_per_s=speed_of_sound_m_per_s,
    )
    return int(width_us)


def _decoded_cm_from_duration_us(duration_us: int) -> float:
    """Return the distance value the Mega sketch prints for ``duration_us``."""

    return (duration_us * 0.0343) / 2.0


def format_firstlight_line(distance_cm: float | None) -> str:
    """Return one line of ``hcsr04_firstlight.ino`` serial output.

    ``None`` models a sensor timeout / no echo.

    Format mirrors the sketch exactly:

    - Echo present: ``"<duration> us  <distance> cm"`` (two spaces between
      ``us`` and the next number; ``distance`` printed with one decimal).
    - Timeout:      ``"out of range / no echo"``.
    """

    if distance_cm is None:
        return FIRSTLIGHT_TIMEOUT_LINE
    duration_us = _duration_us_for_cm(distance_cm)
    return f"{duration_us} us  {_decoded_cm_from_duration_us(duration_us):.1f} cm"


def replay_firstlight(
    distances_cm: Iterable[float | None],
) -> Iterator[str]:
    """Yield Mega-format lines for a single-sensor distance sequence."""

    for distance_cm in distances_cm:
        yield format_firstlight_line(distance_cm)


def format_cp003_line(
    t_ms: int,
    a_cm: float | None,
    b_cm: float | None,
) -> str:
    """Return one line of ``hcsr04_cp003.ino`` serial output.

    Format mirrors the sketch exactly:
    ``"<t_ms>,<a_us>,<a_cm>,<b_us>,<b_cm>"``

    On timeout, ``us=0`` and ``cm=-1.0`` (matching the sketch's
    sentinel encoding).
    """

    if a_cm is None:
        a_us = 0
        a_cm_str = "-1.0"
    else:
        a_us = _duration_us_for_cm(a_cm)
        a_cm_str = f"{_decoded_cm_from_duration_us(a_us):.1f}"

    if b_cm is None:
        b_us = 0
        b_cm_str = "-1.0"
    else:
        b_us = _duration_us_for_cm(b_cm)
        b_cm_str = f"{_decoded_cm_from_duration_us(b_us):.1f}"

    return f"{t_ms},{a_us},{a_cm_str},{b_us},{b_cm_str}"


def replay_cp003(
    pairs_cm: Iterable[tuple[float | None, float | None]],
    *,
    sample_period_ms: int = 165,
    emit_header: bool = True,
) -> Iterator[str]:
    """Yield Mega-format lines for a two-sensor distance-pair sequence.

    The default ``sample_period_ms=165`` matches the measured
    inter-sample interval observed in the PROX-BENCH-002 face-off
    capture (``docs/domain_runs/PROX-BENCH-002/faceoff.csv``): two
    HC-SR04 triggers with a 50 ms guard plus the sketch's 100 ms
    loop delay land around 150–170 ms between rows on the real bench.
    """

    if emit_header:
        yield CP003_HEADER_LINE

    t_ms = 0
    for a_cm, b_cm in pairs_cm:
        yield format_cp003_line(t_ms, a_cm, b_cm)
        t_ms += sample_period_ms
