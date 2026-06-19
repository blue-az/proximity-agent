"""Render the PROX-XSENSOR-001 evidence visualization.

This is domain-run reporting code for ProximityAgent. It reads the corrected
PROX-XSENSOR-001 measurement packet and writes one self-contained HTML artifact
beside the source data.
"""

from __future__ import annotations

import csv
import html
from dataclasses import dataclass
from pathlib import Path


PACKET_DIR = Path(__file__).parent / "docs" / "domain_runs" / "PROX-XSENSOR-001"
MEASUREMENTS_CSV = PACKET_DIR / "measurements.csv"
RAW_DIR = PACKET_DIR / "raw"
OUTPUT_HTML = PACKET_DIR / "visualization.html"
MM_PER_IN = 25.4


@dataclass(frozen=True)
class Measurement:
    source_file: str
    phase: str
    true_in: float | None
    n: int
    us_mean_mm: float
    us_sd: float
    tof_mean_mm: float
    tof_sd: float
    tof_drop_pct: float

    @property
    def true_mm(self) -> float | None:
        return None if self.true_in is None else self.true_in * MM_PER_IN


@dataclass(frozen=True)
class RawCapture:
    source_file: str
    label: str
    us_values: tuple[float, ...]
    tof_values: tuple[float, ...]


def read_measurements(path: Path = MEASUREMENTS_CSV) -> list[Measurement]:
    with path.open(newline="") as f:
        rows = []
        for row in csv.DictReader(f):
            true_in_raw = row["true_in"].strip()
            rows.append(
                Measurement(
                    source_file=row["source_file"],
                    phase=row["phase"],
                    true_in=float(true_in_raw) if true_in_raw else None,
                    n=int(row["n"]),
                    us_mean_mm=float(row["us_mean_mm"]),
                    us_sd=float(row["us_sd"]),
                    tof_mean_mm=float(row["tof_mean_mm"]),
                    tof_sd=float(row["tof_sd"]),
                    tof_drop_pct=float(row["tof_drop_pct"]),
                )
            )
        return rows


def read_raw_capture(measurement: Measurement) -> RawCapture:
    us_values: list[float] = []
    tof_values: list[float] = []
    with (RAW_DIR / measurement.source_file).open(newline="") as f:
        for row in csv.reader(f):
            if len(row) < 8:
                continue
            try:
                us = float(row[2])
                tof = float(row[7])
            except ValueError:
                continue
            if us >= 0:
                us_values.append(us)
            if tof >= 0:
                tof_values.append(tof)

    label = f'{measurement.true_in:g}"' if measurement.true_in is not None else "raw"
    return RawCapture(
        source_file=measurement.source_file,
        label=label,
        us_values=tuple(us_values),
        tof_values=tuple(tof_values),
    )


def fit_line(points: list[tuple[float, float]]) -> tuple[float, float]:
    n = len(points)
    x_bar = sum(x for x, _ in points) / n
    y_bar = sum(y for _, y in points) / n
    denom = sum((x - x_bar) ** 2 for x, _ in points)
    slope = sum((x - x_bar) * (y - y_bar) for x, y in points) / denom
    intercept = y_bar - slope * x_bar
    return slope, intercept


def map_range(value: float, src_min: float, src_max: float, dst_min: float, dst_max: float) -> float:
    if src_max == src_min:
        return (dst_min + dst_max) / 2
    frac = (value - src_min) / (src_max - src_min)
    return dst_min + frac * (dst_max - dst_min)


def polyline(values: list[tuple[float, float]], color: str, width: float = 2.0) -> str:
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in values)
    return f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}" />'


def circle(x: float, y: float, color: str, title: str, radius: float = 4.5) -> str:
    return (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{color}">'
        f"<title>{html.escape(title)}</title></circle>"
    )


def chart_approach(rows: list[Measurement]) -> str:
    width, height = 860, 420
    left, right, top, bottom = 68, 22, 28, 56
    plot_w = width - left - right
    plot_h = height - top - bottom
    x_min, x_max = 0.0, 370.0
    y_min, y_max = 0.0, 370.0

    def sx(value: float) -> float:
        return map_range(value, x_min, x_max, left, left + plot_w)

    def sy(value: float) -> float:
        return map_range(value, y_min, y_max, top + plot_h, top)

    seen_true_in: set[float] = set()
    fit_rows: list[Measurement] = []
    for row in rows:
        if row.true_in is None or row.true_in in seen_true_in:
            continue
        seen_true_in.add(row.true_in)
        fit_rows.append(row)

    tof_points = [(row.true_mm, row.tof_mean_mm) for row in fit_rows if row.true_mm is not None]
    us_points = [(row.true_mm, row.us_mean_mm) for row in fit_rows if row.true_mm is not None]
    tof_slope, tof_intercept = fit_line(tof_points)
    us_slope, us_intercept = fit_line(us_points)

    grid = []
    for tick in range(0, 401, 50):
        if tick <= 370:
            x = sx(tick)
            y = sy(tick)
            grid.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" class="grid" />')
            grid.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" class="grid" />')
            grid.append(f'<text x="{x:.1f}" y="{height - 24}" class="tick">{tick}</text>')
            grid.append(f'<text x="{left - 12}" y="{y + 4:.1f}" class="tick end">{tick}</text>')

    identity = polyline([(sx(0), sy(0)), (sx(370), sy(370))], "#666", 1.5)
    tof_fit = polyline(
        [(sx(0), sy(tof_intercept)), (sx(370), sy(tof_slope * 370 + tof_intercept))],
        "#1f77b4",
        2.0,
    )
    us_fit = polyline(
        [(sx(0), sy(us_intercept)), (sx(370), sy(us_slope * 370 + us_intercept))],
        "#d95f02",
        2.0,
    )

    points = []
    for row in rows:
        assert row.true_mm is not None
        label = f'{row.true_in:g}" true; laser {row.tof_mean_mm:.1f} mm; ultrasonic {row.us_mean_mm:.1f} mm'
        points.append(circle(sx(row.true_mm), sy(row.tof_mean_mm), "#1f77b4", label))
        points.append(circle(sx(row.true_mm), sy(row.us_mean_mm), "#d95f02", label))

    return f"""
<section>
  <h2>Approach Sweep: Sensor Mean vs Set Distance</h2>
  <svg viewBox="0 0 {width} {height}" role="img" aria-label="Approach sweep chart">
    <rect x="0" y="0" width="{width}" height="{height}" class="panel" />
    {''.join(grid)}
    <line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" class="axis" />
    <line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" class="axis" />
    {identity}
    {tof_fit}
    {us_fit}
    {''.join(points)}
    <text x="{width / 2:.1f}" y="{height - 6}" class="axis-label">set distance, mm</text>
    <text x="18" y="{height / 2:.1f}" class="axis-label rotate">sensor mean, mm</text>
    <text x="{left + 16}" y="{top + 22}" class="legend">gray: 1:1</text>
    <text x="{left + 16}" y="{top + 44}" class="legend blue">laser fit: {tof_slope:.2f}x + {tof_intercept:.0f} mm</text>
    <text x="{left + 16}" y="{top + 66}" class="legend orange">ultrasonic fit: {us_slope:.2f}x + {us_intercept:.0f} mm</text>
  </svg>
</section>
"""


def chart_residuals(rows: list[Measurement]) -> str:
    width, height = 860, 300
    left, right, top, bottom = 68, 22, 24, 54
    plot_w = width - left - right
    plot_h = height - top - bottom
    x_min, x_max = 0.0, 370.0
    y_min, y_max = -45.0, 45.0

    def sx(value: float) -> float:
        return map_range(value, x_min, x_max, left, left + plot_w)

    def sy(value: float) -> float:
        return map_range(value, y_min, y_max, top + plot_h, top)

    grid = [f'<line x1="{left}" y1="{sy(0):.1f}" x2="{left + plot_w}" y2="{sy(0):.1f}" class="zero" />']
    for tick in [-40, -20, 0, 20, 40]:
        y = sy(tick)
        grid.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" class="grid" />')
        grid.append(f'<text x="{left - 12}" y="{y + 4:.1f}" class="tick end">{tick}</text>')
    for tick in range(0, 401, 50):
        if tick <= 370:
            x = sx(tick)
            grid.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" class="grid" />')
            grid.append(f'<text x="{x:.1f}" y="{height - 22}" class="tick">{tick}</text>')

    points = []
    for row in rows:
        assert row.true_mm is not None
        tof_resid = row.tof_mean_mm - row.true_mm
        us_resid = row.us_mean_mm - row.true_mm
        label = f'{row.true_in:g}" true; laser error {tof_resid:+.1f} mm; ultrasonic error {us_resid:+.1f} mm'
        points.append(circle(sx(row.true_mm), sy(tof_resid), "#1f77b4", label))
        points.append(circle(sx(row.true_mm), sy(us_resid), "#d95f02", label))

    return f"""
<section>
  <h2>Residual Error Against Set Distance</h2>
  <svg viewBox="0 0 {width} {height}" role="img" aria-label="Residual error chart">
    <rect x="0" y="0" width="{width}" height="{height}" class="panel" />
    {''.join(grid)}
    <line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" class="axis" />
    <line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" class="axis" />
    {''.join(points)}
    <text x="{width / 2:.1f}" y="{height - 6}" class="axis-label">set distance, mm</text>
    <text x="18" y="{height / 2:.1f}" class="axis-label rotate">sensor minus set distance, mm</text>
  </svg>
</section>
"""


def sparkline(capture: RawCapture) -> str:
    width, height = 212, 104
    left, right, top, bottom = 8, 8, 14, 16
    values = list(capture.us_values + capture.tof_values)
    y_min = min(values) if values else 0.0
    y_max = max(values) if values else 1.0

    def make_points(series: tuple[float, ...]) -> list[tuple[float, float]]:
        if not series:
            return []
        pts = []
        for index, value in enumerate(series):
            x = map_range(index, 0, max(len(series) - 1, 1), left, width - right)
            y = map_range(value, y_min, y_max, height - bottom, top)
            pts.append((x, y))
        return pts

    return f"""
<article class="spark-card">
  <div class="spark-title">{html.escape(capture.label)} <span>{html.escape(capture.source_file)}</span></div>
  <svg viewBox="0 0 {width} {height}" role="img" aria-label="Raw capture trace">
    <rect x="0" y="0" width="{width}" height="{height}" class="mini-panel" />
    {polyline(make_points(capture.tof_values), "#1f77b4", 1.4)}
    {polyline(make_points(capture.us_values), "#d95f02", 1.4)}
    <text x="{left}" y="{height - 4}" class="mini-label">{y_min:.0f}-{y_max:.0f} mm</text>
  </svg>
</article>
"""


def render_html(measurements: list[Measurement]) -> str:
    approach = [row for row in measurements if row.phase == "approach_sweep"]
    captures = [read_raw_capture(row) for row in measurements]
    total_raw = len(captures)
    trusted = len(approach)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PROX-XSENSOR-001 Visualization</title>
<style>
  :root {{
    color-scheme: light;
    --ink: #202124;
    --muted: #5f6368;
    --line: #dadce0;
    --panel: #fafafa;
    --laser: #1f77b4;
    --ultra: #d95f02;
  }}
  body {{
    margin: 0;
    font: 15px/1.45 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    color: var(--ink);
    background: #fff;
  }}
  main {{
    max-width: 980px;
    margin: 0 auto;
    padding: 28px 20px 48px;
  }}
  h1 {{
    font-size: 28px;
    margin: 0 0 8px;
    letter-spacing: 0;
  }}
  h2 {{
    font-size: 18px;
    margin: 28px 0 10px;
    letter-spacing: 0;
  }}
  p {{
    max-width: 860px;
    margin: 0 0 10px;
    color: var(--muted);
  }}
  .key {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px 18px;
    margin: 16px 0 8px;
    color: var(--muted);
  }}
  .dot {{
    display: inline-block;
    width: 10px;
    height: 10px;
    margin-right: 6px;
    border-radius: 999px;
    vertical-align: -1px;
  }}
  .laser {{ color: var(--laser); }}
  .ultra {{ color: var(--ultra); }}
  svg {{
    width: 100%;
    height: auto;
    display: block;
  }}
  .panel, .mini-panel {{
    fill: var(--panel);
    stroke: var(--line);
  }}
  .grid {{
    stroke: #e8eaed;
    stroke-width: 1;
  }}
  .axis {{
    stroke: #3c4043;
    stroke-width: 1.2;
  }}
  .zero {{
    stroke: #80868b;
    stroke-width: 1.3;
  }}
  .tick, .axis-label, .legend, .mini-label {{
    fill: var(--muted);
    font-size: 12px;
    text-anchor: middle;
  }}
  .tick.end {{
    text-anchor: end;
  }}
  .mini-label {{
    text-anchor: start;
  }}
  .axis-label {{
    font-weight: 600;
  }}
  .rotate {{
    transform-box: fill-box;
    transform-origin: center;
    transform: rotate(-90deg);
  }}
  .legend {{
    text-anchor: start;
    font-size: 13px;
  }}
  .legend.blue {{
    fill: var(--laser);
  }}
  .legend.orange {{
    fill: var(--ultra);
  }}
  .spark-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(212px, 1fr));
    gap: 12px;
  }}
  .spark-card {{
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
    background: #fff;
  }}
  .spark-title {{
    padding: 8px 9px 0;
    font-size: 13px;
    font-weight: 650;
  }}
  .spark-title span {{
    display: block;
    margin-top: 1px;
    color: var(--muted);
    font-weight: 400;
    font-size: 11px;
    overflow-wrap: anywhere;
  }}
  footer {{
    margin-top: 24px;
    color: var(--muted);
    font-size: 13px;
  }}
</style>
</head>
<body>
<main>
  <h1>PROX-XSENSOR-001: Co-located Laser ToF vs Ultrasonic</h1>
  <p>Domain-run visualization for the corrected ProximityAgent bench packet. It uses {trusted}
  trusted approach-sweep rows, including the 14 inch closure repeat, plus {total_raw} raw captures.
  Exploratory rows are shown only as raw traces.</p>
  <div class="key">
    <span><span class="dot" style="background: var(--laser)"></span>Laser ToF</span>
    <span><span class="dot" style="background: var(--ultra)"></span>Ultrasonic</span>
  </div>
  {chart_approach(approach)}
  {chart_residuals(approach)}
  <section>
    <h2>Raw Capture Jitter</h2>
    <p>Each card overlays valid raw samples for one capture. Laser dropouts encoded as -1 in the
    source CSV are omitted from the trace, not imputed.</p>
    <div class="spark-grid">
      {''.join(sparkline(capture) for capture in captures)}
    </div>
  </section>
  <footer>
    Source: measurements.csv and raw/*.csv in PROX-XSENSOR-001. The visualization does not apply
    the withdrawn laser+12 or sloped-ultrasonic models.
  </footer>
</main>
</body>
</html>
"""


def main() -> int:
    measurements = read_measurements()
    OUTPUT_HTML.write_text(render_html(measurements), encoding="utf-8")
    print(f"Wrote {OUTPUT_HTML.relative_to(Path.cwd())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
