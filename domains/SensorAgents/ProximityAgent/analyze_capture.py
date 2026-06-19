"""PROX-BENCH-003 capture analyzer.

Reads a paired-distance capture CSV (the schema written by
``prox_ble_capture.run_capture``) and computes the per-phase statistics
that the PROX-BENCH-003 stop criterion turns on:

    sample,time_us,phase,a_mm,b_mm,diff_mm

Most importantly: :meth:`CaptureAnalysis.close_approach_collapsed` returns
the boolean primitive that the eventual clinical alarm fires on — true
iff the ``close_approach`` phase's mean absolute differential dropped to
a small fraction of the ``baseline_far`` phase's mean absolute
differential.

Scope, restated for this layer:
    - Analysis only. This module does not capture, alarm, or plot.
    - It is deliberately agnostic to whether the input CSV was generated
      by the sim or by a real BLE bench capture; the schema is the same
      and the analysis logic should treat them identically.
    - The collapse-detection threshold is exposed as a parameter and
      defaulted conservatively. Clinical tuning is policy-level, out of
      scope for this module.
"""

from __future__ import annotations

import csv
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping


# Phase labels that match PROX-BENCH-003 Step-1 decisions; the analyzer
# also accepts arbitrary phase labels (any string in the CSV's ``phase``
# column becomes its own bucket) but these three are the ones with named
# properties on the result for ergonomic access.
BASELINE_FAR = "baseline_far"
CLOSE_APPROACH = "close_approach"
RETURN_FAR = "return_far"


@dataclass(frozen=True)
class PhaseSummary:
    """Per-phase statistics over the absolute differential."""

    phase: str
    n_samples: int
    n_valid: int
    mean_abs_diff_mm: float | None
    std_abs_diff_mm: float | None
    min_abs_diff_mm: float | None
    max_abs_diff_mm: float | None

    @property
    def has_data(self) -> bool:
        return self.mean_abs_diff_mm is not None


@dataclass(frozen=True)
class CaptureAnalysis:
    """Result of analyzing one capture CSV.

    Phases are keyed by their label as it appeared in the CSV; access by
    name via :meth:`phase` or via the named ``baseline_far`` /
    ``close_approach`` / ``return_far`` shorthands.
    """

    phases: dict[str, PhaseSummary] = field(default_factory=dict)

    def phase(self, name: str) -> PhaseSummary | None:
        return self.phases.get(name)

    @property
    def baseline_far(self) -> PhaseSummary | None:
        return self.phases.get(BASELINE_FAR)

    @property
    def close_approach(self) -> PhaseSummary | None:
        return self.phases.get(CLOSE_APPROACH)

    @property
    def return_far(self) -> PhaseSummary | None:
        return self.phases.get(RETURN_FAR)

    def close_approach_collapsed(
        self,
        *,
        collapse_factor: float = 0.2,
        baseline_phase: str = BASELINE_FAR,
        target_phase: str = CLOSE_APPROACH,
    ) -> bool:
        """Return True iff the close-approach differential collapsed.

        The criterion: mean |A-B| during ``target_phase`` is at or below
        ``collapse_factor`` × mean |A-B| during ``baseline_phase``.

        If either phase is missing or has no valid samples, returns False
        (no decision can be made on incomplete data).
        """

        if not (0.0 <= collapse_factor <= 1.0):
            raise ValueError("collapse_factor must be in [0.0, 1.0]")

        baseline = self.phases.get(baseline_phase)
        target = self.phases.get(target_phase)
        if baseline is None or not baseline.has_data:
            return False
        if target is None or not target.has_data:
            return False
        assert baseline.mean_abs_diff_mm is not None
        assert target.mean_abs_diff_mm is not None

        if baseline.mean_abs_diff_mm == 0.0:
            # Pathological — baseline already at zero. Don't claim a
            # collapse; the operator/clinician should be alerted to
            # malformed baseline rather than a false-positive collapse.
            return False

        return target.mean_abs_diff_mm <= (
            collapse_factor * baseline.mean_abs_diff_mm
        )


def analyze_capture_csv(path: str | Path) -> CaptureAnalysis:
    """Read a capture CSV file and return its phase-level analysis."""

    path = Path(path)
    with path.open("r", newline="") as f:
        reader = csv.DictReader(f)
        return analyze_capture_rows(reader)


def analyze_capture_rows(
    rows: Iterable[Mapping[str, str]],
) -> CaptureAnalysis:
    """Analyze an iterable of row dicts (e.g. from ``csv.DictReader``)."""

    # Group |diff_mm| values per phase. Rows where diff_mm is empty (a
    # timeout in either A or B) count toward ``n_samples`` but not toward
    # ``n_valid`` or the stats.
    counts: dict[str, int] = {}
    valid_diffs: dict[str, list[float]] = {}

    for row in rows:
        phase = row.get("phase", "")
        if not phase:
            continue
        counts[phase] = counts.get(phase, 0) + 1
        diff_str = (row.get("diff_mm") or "").strip()
        if not diff_str:
            continue
        try:
            diff = float(diff_str)
        except ValueError:
            continue
        valid_diffs.setdefault(phase, []).append(abs(diff))

    phases: dict[str, PhaseSummary] = {}
    for phase, n_samples in counts.items():
        diffs = valid_diffs.get(phase, [])
        if diffs:
            mean = statistics.mean(diffs)
            std = statistics.pstdev(diffs) if len(diffs) > 1 else 0.0
            phases[phase] = PhaseSummary(
                phase=phase,
                n_samples=n_samples,
                n_valid=len(diffs),
                mean_abs_diff_mm=mean,
                std_abs_diff_mm=std,
                min_abs_diff_mm=min(diffs),
                max_abs_diff_mm=max(diffs),
            )
        else:
            phases[phase] = PhaseSummary(
                phase=phase,
                n_samples=n_samples,
                n_valid=0,
                mean_abs_diff_mm=None,
                std_abs_diff_mm=None,
                min_abs_diff_mm=None,
                max_abs_diff_mm=None,
            )

    return CaptureAnalysis(phases=phases)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Analyze a PROX-BENCH-003 capture CSV.")
    parser.add_argument("input", type=Path, help="Path to the capture CSV")
    parser.add_argument(
        "--collapse-factor",
        type=float,
        default=0.2,
        help="Threshold factor for collapse detection (default: 0.2)",
    )
    args = parser.parse_args()

    if not args.input.exists():
        print(f"Error: File not found: {args.input}")
        return 1

    analysis = analyze_capture_csv(args.input)

    print(f"=== Analysis for {args.input.name} ===")
    for phase in [BASELINE_FAR, CLOSE_APPROACH, RETURN_FAR]:
        summary = analysis.phase(phase)
        if summary:
            print(f"Phase: {phase}")
            print(f"  Samples: {summary.n_samples} total, {summary.n_valid} valid")
            if summary.has_data:
                print(f"  Mean |diff|: {summary.mean_abs_diff_mm:.2f} mm")
                print(f"  Std  |diff|: {summary.std_abs_diff_mm:.2f} mm")
                print(f"  Range: [{summary.min_abs_diff_mm:.2f}, {summary.max_abs_diff_mm:.2f}] mm")
            else:
                print("  (No valid data)")
        else:
            print(f"Phase: {phase} (Missing)")

    collapsed = analysis.close_approach_collapsed(collapse_factor=args.collapse_factor)
    print(f"\nVERDICT: close_approach_collapsed = {str(collapsed).upper()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
