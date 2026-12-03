"""Generate synthetic lab-report PDFs with known ground truth.

Real reports are the only thing that finally proves the extractor, but they
take weeks to collect and cannot be committed to a repo. These fixtures stand
in until then: three deliberately different layouts, each emitted alongside a
JSON file saying exactly what a correct extraction would produce.

What they prove: the extractor handles column order, dotted leaders, "Up to"
and "<" ranges, H/L flag columns, split panels and page breaks.
What they do NOT prove: anything about scanned reports, OCR, or the specific
quirks of any real lab. Treat a green run here as necessary, not sufficient.

    python tools/make_fixtures.py
"""
from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
PAGE_W, PAGE_H = A4

# Each row: label, value, unit, printed range text, expected (low, high)
LAB_A = [
    ("Haemoglobin",        "11.4",  "g/dL",      "13.0 - 17.0",  13.0, 17.0),
    ("Total RBC Count",    "4.21",  "mill/cumm", "4.5 - 5.5",     4.5,  5.5),
    ("Total Leucocyte Count", "7.8", "10^3/uL",  "4.0 - 10.0",    4.0, 10.0),
    ("Platelet Count",     "244",   "10^3/uL",   "150 - 410",   150.0, 410.0),
    ("PCV",                "36.2",  "%",         "40.0 - 50.0",  40.0, 50.0),
    ("MCV",                "86.0",  "fL",        "83.0 - 101.0", 83.0, 101.0),
    ("MCH",                "27.1",  "pg",        "27.0 - 32.0",  27.0, 32.0),
    ("RDW",                "15.8",  "%",         "11.6 - 14.0",  11.6, 14.0),
]

LAB_B = [
    ("Total Cholesterol",  "214",  "mg/dL", "< 200",        None, 200.0),
    ("HDL Cholesterol",    "38",   "mg/dL", "> 40",         40.0, None),
    ("LDL Cholesterol",    "146",  "mg/dL", "Up to 130",    None, 130.0),
    ("Triglycerides",      "180",  "mg/dL", "Up to 150",    None, 150.0),
    ("VLDL Cholesterol",   "36",   "mg/dL", "6 - 38",        6.0,  38.0),
    ("HbA1c",              "6.1",  "%",     "4.0 - 5.6",     4.0,   5.6),
    ("Fasting Blood Sugar", "108", "mg/dL", "70 - 100",     70.0, 100.0),
]

LAB_C = [
    ("S. Creatinine",  "1.42", "mg/dL",  "0.70 - 1.30",  0.70,  1.30),
    ("Blood Urea",     "38",   "mg/dL",  "15 - 40",     15.0,  40.0),
    ("Uric Acid",      "7.8",  "mg/dL",  "3.5 - 7.2",    3.5,   7.2),
    ("Serum Sodium",   "139",  "mEq/L",  "136 - 145",  136.0, 145.0),
    ("Serum Potassium", "5.4", "mEq/L",  "3.5 - 5.1",    3.5,   5.1),
    ("SGPT (ALT)",     "64",   "U/L",    "< 50",        None,  50.0),
    ("SGOT (AST)",     "48",   "U/L",    "< 50",        None,  50.0),
    ("Total Bilirubin", "1.1", "mg/dL",  "0.3 - 1.2",    0.3,   1.2),
    ("Serum Albumin",  "4.2",  "g/dL",   "3.5 - 5.2",    3.5,   5.2),
]


def _header(c: canvas.Canvas, lab: str, title: str) -> float:
    c.setFont("Helvetica-Bold", 13)
    c.drawString(40, PAGE_H - 45, lab)
    c.setFont("Helvetica", 8)
    c.drawString(40, PAGE_H - 58, "Plot 17, Industrial Area  |  NABL accredited")
    c.drawRightString(PAGE_W - 40, PAGE_H - 45, "Patient: A. Sharma")
    c.drawRightString(PAGE_W - 40, PAGE_H - 58, "Age/Sex: 34 Y / M")
    c.drawRightString(PAGE_W - 40, PAGE_H - 71, "Reported: 02/12/2026")
    c.setLineWidth(0.8)
    c.line(40, PAGE_H - 80, PAGE_W - 40, PAGE_H - 80)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(40, PAGE_H - 98, title)
    return PAGE_H - 118


def layout_a(path: Path) -> list[dict]:
    """Classic four columns, a flag column, and a panel heading."""
    c = canvas.Canvas(str(path), pagesize=A4)
    y = _header(c, "Sunrise Diagnostics", "COMPLETE BLOOD COUNT (CBC)")
    cols = (40, 250, 320, 400, 470)
    c.setFont("Helvetica-Bold", 8.5)
    for x, head in zip(cols, ("TEST", "RESULT", "FLAG", "UNITS",
                              "BIOLOGICAL REF. INTERVAL")):
        c.drawString(x, y, head)
    y -= 4
    c.setLineWidth(0.4)
    c.line(40, y, PAGE_W - 40, y)
    y -= 14

    truth = []
    for label, value, unit, rng, low, high in LAB_A:
        flag = ""
        if low is not None and float(value) < low:
            flag = "L"
        elif high is not None and float(value) > high:
            flag = "H"
        c.setFont("Helvetica", 9)
        c.drawString(cols[0], y, label)
        c.setFont("Helvetica-Bold" if flag else "Helvetica", 9)
        c.drawString(cols[1], y, value)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(cols[2], y, flag)
        c.setFont("Helvetica", 9)
        c.drawString(cols[3], y, unit)
        c.drawString(cols[4], y, rng)
        truth.append(_row(label, value, unit, rng, low, high))
        y -= 16

    c.setFont("Helvetica-Oblique", 7.5)
    c.drawString(40, 60, "*** End of Report ***")
    c.save()
    return truth


def layout_b(path: Path) -> list[dict]:
    """Dotted leaders, unit after the range, open-ended ranges."""
    c = canvas.Canvas(str(path), pagesize=A4)
    y = _header(c, "Metro Path Labs", "LIPID PROFILE & GLYCAEMIC SCREEN")
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(40, y, "INVESTIGATION")
    c.drawString(300, y, "OBSERVED VALUE")
    c.drawString(400, y, "UNIT")
    c.drawString(460, y, "REFERENCE")
    y -= 18

    truth = []
    for label, value, unit, rng, low, high in LAB_B:
        c.setFont("Helvetica", 9)
        dots = "." * max(0, 58 - len(label))
        c.drawString(40, y, f"{label} {dots}")
        c.drawString(300, y, value)
        c.drawString(400, y, unit)
        c.drawString(460, y, rng)
        truth.append(_row(label, value, unit, rng, low, high))
        y -= 17
    c.save()
    return truth


def layout_c(path: Path) -> list[dict]:
    """Two panels split across a page break, and a trailing note block."""
    c = canvas.Canvas(str(path), pagesize=A4)
    y = _header(c, "City Hospital Laboratory", "RENAL FUNCTION TEST")
    truth = []

    def head(yy: float) -> float:
        c.setFont("Helvetica-Bold", 8.5)
        for x, t in zip((40, 280, 360, 440),
                        ("Parameter", "Value", "Units", "Normal Range")):
            c.drawString(x, yy, t)
        return yy - 16

    y = head(y)
    for i, (label, value, unit, rng, low, high) in enumerate(LAB_C):
        if i == 5:  # force a page break mid-report, then a new panel heading
            c.setFont("Helvetica-Oblique", 7.5)
            c.drawString(40, 60, "Page 1 of 2")
            c.showPage()
            y = _header(c, "City Hospital Laboratory", "LIVER FUNCTION TEST")
            y = head(y)
        c.setFont("Helvetica", 9)
        c.drawString(40, y, label)
        c.drawString(280, y, value)
        c.drawString(360, y, unit)
        c.drawString(440, y, rng)
        truth.append(_row(label, value, unit, rng, low, high))
        y -= 16

    y -= 10
    c.setFont("Helvetica-Bold", 8)
    c.drawString(40, y, "Note:")
    c.setFont("Helvetica", 8)
    c.drawString(70, y, "Values should be correlated clinically. "
                        "Kindly discuss with your physician.")
    c.setFont("Helvetica-Oblique", 7.5)
    c.drawString(40, 60, "Page 2 of 2")
    c.save()
    return truth


def _row(label, value, unit, rng, low, high) -> dict:
    return {"label": label, "value": float(value), "unit": unit,
            "range_text": rng, "low": low, "high": high}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in (("lab_a_cbc", layout_a), ("lab_b_lipid", layout_b),
                     ("lab_c_rft_lft", layout_c)):
        pdf = OUT / f"{name}.pdf"
        truth = fn(pdf)
        (OUT / f"{name}.json").write_text(
            json.dumps(truth, indent=2), encoding="utf-8")
        print(f"  {pdf.name:22s} {len(truth):2d} rows")
    print(f"written to {OUT}")


if __name__ == "__main__":
    main()
