"""A sample report for the landing page and /sample.

These rows are what a real lab prints, and they go through `build_report`
exactly as an upload's rows would: the same mapping, the same classifier, the
same explainer and the same number check. Nothing here is a mocked-up result.
The values match the synthetic fixtures in tests/, so the sample and the test
suite describe the same patient.
"""
from __future__ import annotations

from .models import RawResult
from .pipeline import Report, build_report

SAMPLE_LABEL = "Sample report"

SAMPLE_ROWS: tuple[RawResult, ...] = (
    RawResult("Haemoglobin", "11.4", "g/dL", "13.0 - 17.0"),
    RawResult("Platelet Count", "244", "10^3/uL", "150 - 410"),
    RawResult("Total Cholesterol", "214", "mg/dL", "< 200"),
    RawResult("HDL Cholesterol", "38", "mg/dL", "> 40"),
    RawResult("LDL Cholesterol", "146", "mg/dL", "Up to 130"),
    RawResult("HbA1c", "6.1", "%", "4.0 - 5.6"),
    RawResult("TSH", "2.1", "uIU/mL", "0.4 - 4.0"),
    RawResult("SGPT (ALT)", "64", "U/L", "< 50"),
    RawResult("Albumin", "4.2", "g/dL", "3.5 - 5.2"),
    RawResult("Serum Creatinine", "1.1", "mg/dL", "0.70 - 1.30"),
    # Outside the dictionary on purpose, so the sample shows the
    # "rows we did not explain" table as well.
    RawResult("Vitamin B12", "180", "pg/mL", "211 - 911"),
)


def sample_report() -> Report:
    return build_report(SAMPLE_LABEL, list(SAMPLE_ROWS))
