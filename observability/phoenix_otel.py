"""No-op telemetry shim for the standalone proximity-agent extraction.

The full Project Phoenix domain wires OpenTelemetry tracing here; this stub keeps
the simulation code importable without carrying the parent repo's exporter/endpoint
configuration into a public snapshot. Replace with the real module to re-enable tracing.
"""
from contextlib import contextmanager
def set_span_attribute(*a, **k): pass
def add_event(*a, **k): pass
def shutdown_otel(*a, **k): pass
@contextmanager
def trace_span(*a, **k):
    yield None
