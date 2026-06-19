"""Stub for build_html_report. The full HTML report builder lives in the parent
cockpit; this minimal stand-in keeps generate_clinical_dashboard importable in the
standalone extraction."""
def build_html_report(*args, **kwargs):
    return "<html><body><p>report_builder is stubbed in the standalone extraction.</p></body></html>"
