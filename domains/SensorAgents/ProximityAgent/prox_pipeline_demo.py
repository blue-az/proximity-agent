"""End-to-end PROX-BENCH-003 software pipeline demonstration.

Chains the three software layers tonight built into one command:

    1. ``SimCaptureSource`` produces a scripted three-phase paired-distance
       trace (baseline_far → close_approach → return_far).
    2. ``run_capture`` writes the standard CSV schema
       ``sample,time_us,phase,a_mm,b_mm,diff_mm``.
    3. ``analyze_capture_csv`` reads the CSV and reports the per-phase
       statistics plus the ``close_approach_collapsed`` boolean — the
       primitive the eventual clinical alarm fires on.

The script prints a human-readable summary and exits with status 0 if the
collapse fired or 1 if it did not. That makes the end-to-end PROX-BENCH-003
software pipeline a single-command, scriptable verification:

    python -m domains.SensorAgents.ProximityAgent.prox_pipeline_demo \\
        --output /tmp/demo.csv

Today the data source is the sim. When the nRF52840 BLE peripherals come
online, swap ``SimCaptureSource`` for ``BLECaptureSource`` here — the CSV
schema, analyzer, and verdict primitive are unchanged.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, TextIO

from domains.SensorAgents.ProximityAgent.analyze_capture import (
    BASELINE_FAR,
    CLOSE_APPROACH,
    RETURN_FAR,
    CaptureAnalysis,
    PhaseSummary,
    analyze_capture_csv,
)
from domains.SensorAgents.ProximityAgent.hcsr04_pair_sim import (
    DEFAULT_SAMPLE_PERIOD_US,
)
from domains.SensorAgents.ProximityAgent.prox_ble_capture import (
    PhaseStep,
    write_capture_csv,
)


DEFAULT_COLLAPSE_FACTOR = 0.2


@dataclass(frozen=True)
class PipelineResult:
    csv_path: Path
    analysis: CaptureAnalysis
    collapsed: bool
    collapse_factor: float


def run_pipeline(
    output_path: str | Path,
    *,
    samples_per_phase: int = 10,
    sample_period_us: float = DEFAULT_SAMPLE_PERIOD_US,
    collapse_factor: float = DEFAULT_COLLAPSE_FACTOR,
    baseline_a_mm: float = 800.0,
    baseline_b_mm: float = 750.0,
    close_a_mm: float = 50.0,
    close_b_mm: float = 50.0,
) -> PipelineResult:
    """Run the full sim → capture → analyze pipeline once."""

    script = (
        PhaseStep(BASELINE_FAR, samples_per_phase, baseline_a_mm, baseline_b_mm),
        PhaseStep(CLOSE_APPROACH, samples_per_phase, close_a_mm, close_b_mm),
        PhaseStep(RETURN_FAR, samples_per_phase, baseline_a_mm, baseline_b_mm),
    )
    output_path = Path(output_path)
    write_capture_csv(
        output_path, script=script, sample_period_us=sample_period_us
    )
    analysis = analyze_capture_csv(output_path)
    collapsed = analysis.close_approach_collapsed(collapse_factor=collapse_factor)
    return PipelineResult(
        csv_path=output_path,
        analysis=analysis,
        collapsed=collapsed,
        collapse_factor=collapse_factor,
    )


def _fmt_phase(summary: PhaseSummary | None, label: str) -> str:
    if summary is None or not summary.has_data:
        return f"  {label:14s}: (no valid samples)"
    return (
        f"  {label:14s}: {summary.n_valid:>3d}/{summary.n_samples:<3d} valid, "
        f"mean |diff| = {summary.mean_abs_diff_mm:>6.2f} mm "
        f"(std {summary.std_abs_diff_mm:.2f}, "
        f"range {summary.min_abs_diff_mm:.1f}-{summary.max_abs_diff_mm:.1f})"
    )


def render_report(result: PipelineResult, *, output: TextIO) -> None:
    """Render the human-readable end-of-pipeline summary."""

    a = result.analysis
    print("=== PROX-BENCH-003 software pipeline demo ===", file=output)
    print(f"CSV written: {result.csv_path}", file=output)
    print("", file=output)
    print("Per-phase summary (over |A - B|):", file=output)
    print(_fmt_phase(a.baseline_far, BASELINE_FAR), file=output)
    print(_fmt_phase(a.close_approach, CLOSE_APPROACH), file=output)
    print(_fmt_phase(a.return_far, RETURN_FAR), file=output)
    print("", file=output)
    print("Stop criterion (close_approach_collapsed):", file=output)
    baseline = a.baseline_far
    close = a.close_approach
    if (
        baseline is not None
        and baseline.mean_abs_diff_mm is not None
        and close is not None
        and close.mean_abs_diff_mm is not None
    ):
        threshold = result.collapse_factor * baseline.mean_abs_diff_mm
        print(
            f"  baseline_far  mean : {baseline.mean_abs_diff_mm:.2f} mm",
            file=output,
        )
        print(
            f"  close_approach mean: {close.mean_abs_diff_mm:.2f} mm",
            file=output,
        )
        print(
            f"  threshold ({result.collapse_factor:.2f} × baseline): {threshold:.2f} mm",
            file=output,
        )
        relation = "<=" if close.mean_abs_diff_mm <= threshold else ">"
        print(
            f"  comparison: {close.mean_abs_diff_mm:.2f} {relation} {threshold:.2f}",
            file=output,
        )
    print("", file=output)
    verdict = "TRUE  (collapse fired)" if result.collapsed else "FALSE (no collapse)"
    print(f"VERDICT: close_approach_collapsed = {verdict}", file=output)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the PROX-BENCH-003 software pipeline end-to-end: "
            "sim → capture CSV → analyze → verdict."
        )
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("/tmp/prox_pipeline_demo.csv"),
        help="Destination CSV for the simulated capture",
    )
    parser.add_argument(
        "--samples-per-phase",
        type=int,
        default=10,
        help="Number of samples per scripted phase (default 10)",
    )
    parser.add_argument(
        "--sample-period-us",
        type=float,
        default=DEFAULT_SAMPLE_PERIOD_US,
        help="Inter-sample period in microseconds",
    )
    parser.add_argument(
        "--collapse-factor",
        type=float,
        default=DEFAULT_COLLAPSE_FACTOR,
        help=(
            "close_approach mean |diff| must be ≤ "
            "collapse_factor × baseline_far mean |diff| to fire (default 0.2)"
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    result = run_pipeline(
        args.output,
        samples_per_phase=args.samples_per_phase,
        sample_period_us=args.sample_period_us,
        collapse_factor=args.collapse_factor,
    )
    render_report(result, output=sys.stdout)
    return 0 if result.collapsed else 1


if __name__ == "__main__":
    raise SystemExit(main())
