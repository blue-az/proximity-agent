"""Verify the sweep produces a predictable, monotonic shoulder-knee envelope."""

from __future__ import annotations

import csv
import math

import pytest

from sweep import HIP_MAX_DEG, OUTPUT_CSV, run

# Geometry constants from model.xml (meters).
H_SHOULDER_ABOVE_HIP = 0.5
THIGH_LENGTH = 0.45

# Closed-form distance for hip-only motion with straight knee:
#   d = sqrt(L^2 + h^2 + 2*h*L*cos(theta))
def _expected_mm(hip_deg: float) -> float:
    theta = math.radians(hip_deg)
    d = math.sqrt(
        THIGH_LENGTH**2
        + H_SHOULDER_ABOVE_HIP**2
        + 2 * H_SHOULDER_ABOVE_HIP * THIGH_LENGTH * math.cos(theta)
    )
    return d * 1000.0


@pytest.fixture(scope="module")
def trajectory():
    return run()


def test_csv_written_with_expected_header(trajectory):
    assert OUTPUT_CSV.exists()
    with OUTPUT_CSV.open() as f:
        header = next(csv.reader(f))
    assert header == ["time_s", "phase", "shoulder_knee_mm"]


def test_both_phases_present(trajectory):
    phases = {phase for _, phase, _ in trajectory}
    assert phases == {"lift", "lower"}


def test_lift_phase_monotonically_decreases(trajectory):
    lift = [d for _, phase, d in trajectory if phase == "lift"]
    assert len(lift) >= 10
    for prev, curr in zip(lift, lift[1:]):
        assert curr <= prev + 1e-6, "shoulder-knee distance should not grow during lift"


def test_lower_phase_monotonically_increases(trajectory):
    lower = [d for _, phase, d in trajectory if phase == "lower"]
    assert len(lower) >= 10
    for prev, curr in zip(lower, lower[1:]):
        assert curr >= prev - 1e-6, "shoulder-knee distance should not shrink during lower"


def test_endpoints_match_closed_form(trajectory):
    lift = [d for _, phase, d in trajectory if phase == "lift"]
    # Start of lift: hip at 0 deg
    assert lift[0] == pytest.approx(_expected_mm(0.0), abs=0.5)
    # End of lift: hip at HIP_MAX_DEG
    assert lift[-1] == pytest.approx(_expected_mm(HIP_MAX_DEG), abs=0.5)


def test_lift_and_lower_are_symmetric(trajectory):
    lift = [d for _, phase, d in trajectory if phase == "lift"]
    lower = [d for _, phase, d in trajectory if phase == "lower"]
    # End of lift ≈ start of lower (same pose: hip fully lifted)
    assert abs(lift[-1] - lower[0]) < 0.5
    # Start of lift ≈ end of lower (same pose: hip at rest)
    assert abs(lift[0] - lower[-1]) < 0.5


def test_envelope_is_realistic_for_proximity(trajectory):
    distances = [d for _, _, d in trajectory]
    # Expect ~673mm at hip-90 and ~950mm at hip-0 for the modeled geometry.
    assert 600.0 < min(distances) < 720.0
    assert 900.0 < max(distances) < 980.0
