"""Sample reports for the landing page, /sample and /sample/trends.

These rows are what a real lab prints, and they go through `build_report`
exactly as an upload's rows would: the same mapping, the same classifier, the
same explainer and the same number check. Nothing here is a mocked-up result.
The patient is invented. The numbers were chosen so that each feature of the
page has something to show.
"""
from __future__ import annotations

from datetime import date

from .models import RawResult
from .patient import Patient
from .pipeline import Report, build_report

SAMPLE_LABEL = "Sample report"


def _rows(*rows: tuple[str, str, str, str]) -> tuple[RawResult, ...]:
    return tuple(RawResult(*r) for r in rows)


SAMPLE_ROWS: tuple[RawResult, ...] = _rows(
    ("Haemoglobin", "11.4", "g/dL", "13.0 - 17.0"),
    ("Total RBC Count", "4.75", "mill/cumm", "4.5 - 5.5"),
    ("Total WBC Count", "7,200", "/cumm", "4,000 - 10,000"),
    ("Platelet Count", "2.44", "lakhs/cumm", "1.50 - 4.10"),
    ("PCV", "36.1", "%", "40.0 - 50.0"),
    ("MCV", "76.0", "fL", "83.0 - 101.0"),
    ("MCH", "24.0", "pg", "27.0 - 32.0"),
    ("Total Cholesterol", "214", "mg/dL", "< 200"),
    ("HDL Cholesterol", "38", "mg/dL", "> 40"),
    ("LDL Cholesterol", "146", "mg/dL", "Up to 130"),
    ("Triglycerides", "154", "mg/dL", "Up to 150"),
    ("TSH", "2.1", "uIU/mL", "0.4 - 4.0"),
    ("HbA1c", "6.1", "%", "4.0 - 5.6"),
    ("SGPT (ALT)", "64", "U/L", "< 50"),
    ("Albumin", "4.2", "g/dL", "3.5 - 5.2"),
    ("Serum Creatinine", "1.1", "mg/dL", "0.70 - 1.30"),
    ("Ferritin", "11", "ng/mL", "22 - 322"),
    ("Vitamin B12", "315", "pg/mL", "211 - 911"),
    # Outside the dictionary, but the lab printed a range: judged, not explained.
    ("Homocysteine", "13.2", "umol/L", "5.0 - 15.0"),
    # Outside the dictionary with no range at all, so the sample also shows the
    # "rows we did not explain" table.
    ("Reticulocyte Hb Equivalent", "27", "pg", ""),
)

SAMPLE_PATIENT = Patient(age=34, sex="male", date=date(2026, 12, 2))

#: The same invented patient on two earlier dates.
_EARLIER: tuple[tuple[str, date, float, tuple[RawResult, ...]], ...] = (
    ("Sample, January", date(2026, 1, 14), 33, _rows(
        ("Haemoglobin", "13.6", "g/dL", "13.0 - 17.0"),
        ("Platelet Count", "261", "10^3/uL", "150 - 410"),
        ("MCV", "84.1", "fL", "83.0 - 101.0"),
        ("Total Cholesterol", "208", "mg/dL", "< 200"),
        ("HDL Cholesterol", "40", "mg/dL", "> 40"),
        ("LDL Cholesterol", "139", "mg/dL", "Up to 130"),
        ("Triglycerides", "131", "mg/dL", "Up to 150"),
        ("HbA1c", "5.7", "%", "4.0 - 5.6"),
        ("SGPT (ALT)", "41", "U/L", "< 50"),
        ("Serum Creatinine", "1.0", "mg/dL", "0.70 - 1.30"),
        ("Ferritin", "34", "ng/mL", "22 - 322"))),
    ("Sample, June", date(2026, 6, 23), 34, _rows(
        ("Haemoglobin", "12.5", "g/dL", "13.0 - 17.0"),
        ("Platelet Count", "238", "10^3/uL", "150 - 410"),
        ("MCV", "80.2", "fL", "83.0 - 101.0"),
        ("Total Cholesterol", "221", "mg/dL", "< 200"),
        ("HDL Cholesterol", "39", "mg/dL", "> 40"),
        ("LDL Cholesterol", "150", "mg/dL", "Up to 130"),
        ("Triglycerides", "162", "mg/dL", "Up to 150"),
        ("HbA1c", "5.9", "%", "4.0 - 5.6"),
        ("SGPT (ALT)", "52", "U/L", "< 50"),
        ("Serum Creatinine", "1.1", "mg/dL", "0.70 - 1.30"),
        ("Ferritin", "19", "ng/mL", "22 - 322"))),
)


def sample_report() -> Report:
    return build_report(SAMPLE_LABEL, list(SAMPLE_ROWS), patient=SAMPLE_PATIENT)


def sample_history() -> list[Report]:
    earlier = [build_report(label, list(rows), patient=Patient(age, "male", when))
               for label, when, age, rows in _EARLIER]
    return [*earlier, sample_report()]
