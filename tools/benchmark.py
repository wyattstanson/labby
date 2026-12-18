"""Measure the reader on synthetic reports with known answers.

    python tools/benchmark.py                     score the working tree
    python tools/benchmark.py --first <commit>    score an old commit as well
    python tools/benchmark.py --write             save to labexplain/benchmark.json

Each report is drawn with reportlab in one of eleven layouts seen on Indian lab
reports, with values picked at random from a fixed seed. The reader gets the
PDF and nothing else, and every result lands in exactly one bucket:

    right     value, limits and verdict all correct
    refused   shown to the user as not read or not judged, with a reason
    missed    absent from the page with no explanation
    wrong     shown with a wrong value, limit or verdict

"wrong" and "missed" are the two that can hurt someone. A refusal is an
inconvenience.

What this does not prove: anything about a real lab's PDF. The layouts were
drawn by the person who wrote the reader. It exists to catch regressions and to
compare versions on equal terms, and the page that shows it says so.
"""
from __future__ import annotations

import argparse
import io
import json
import random
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "labexplain" / "benchmark.json"
SEED = 20261218
PER_LAYOUT = 12

# code, printed name, long name, unit, low, high, decimals
CONVENTIONAL = [
    ("hemoglobin", "Haemoglobin", "Haemoglobin (Hb)", "g/dL", 13.0, 17.0, 1),
    ("rbc", "Total RBC Count", "Red Blood Cell Count (RBC)", "mill/cumm", 4.5, 5.5, 2),
    ("hematocrit", "PCV", "Packed Cell Volume (PCV)", "%", 40.0, 50.0, 1),
    ("mcv", "MCV", "Mean Corpuscular Volume (MCV)", "fL", 83.0, 101.0, 1),
    ("mch", "MCH", "Mean Corpuscular Hb (MCH)", "pg", 27.0, 32.0, 1),
    ("rdw", "RDW", "RDW-CV", "%", 11.6, 14.0, 1),
    ("neutrophils", "Neutrophils", "Neutrophils", "%", 40, 75, 0),
    ("lymphocytes", "Lymphocytes", "Lymphocytes", "%", 20, 45, 0),
    ("total_cholesterol", "Total Cholesterol", "Cholesterol, Total", "mg/dL", None, 200, 0),
    ("hdl", "HDL Cholesterol", "HDL Cholesterol", "mg/dL", 40, None, 0),
    ("ldl", "LDL Cholesterol", "LDL Cholesterol (Calculated)", "mg/dL", None, 130, 0),
    ("triglycerides", "Triglycerides", "Serum Triglycerides", "mg/dL", None, 150, 0),
    ("hba1c", "HbA1c", "Glycated Haemoglobin (HbA1c)", "%", 4.0, 5.6, 1),
    ("fasting_glucose", "Fasting Blood Sugar", "Glucose, Fasting", "mg/dL", 70, 100, 0),
    ("tsh", "TSH", "Thyroid Stimulating Hormone (TSH)", "uIU/mL", 0.4, 4.0, 2),
    ("ft4", "Free T4", "Free Thyroxine (FT4)", "ng/dL", 0.8, 1.8, 2),
    ("alt", "SGPT (ALT)", "Alanine Aminotransferase (SGPT)", "U/L", None, 50, 0),
    ("ast", "SGOT (AST)", "Aspartate Aminotransferase (SGOT)", "U/L", None, 50, 0),
    ("alp", "Alkaline Phosphatase", "Alkaline Phosphatase (ALP)", "U/L", 40, 130, 0),
    ("total_bilirubin", "Total Bilirubin", "Bilirubin, Total", "mg/dL", 0.3, 1.2, 1),
    ("albumin", "Serum Albumin", "Albumin", "g/dL", 3.5, 5.2, 1),
    ("creatinine", "Serum Creatinine", "S. Creatinine", "mg/dL", 0.7, 1.3, 2),
    ("urea", "Blood Urea", "Urea", "mg/dL", 15, 40, 0),
    ("uric_acid", "Uric Acid", "Serum Uric Acid", "mg/dL", 3.5, 7.2, 1),
    ("sodium", "Sodium", "Serum Sodium", "mEq/L", 136, 145, 0),
    ("potassium", "Potassium", "Serum Potassium", "mEq/L", 3.5, 5.1, 1),
    ("calcium", "Calcium", "Serum Calcium", "mg/dL", 8.6, 10.3, 1),
    ("vitamin_b12", "Vitamin B12", "Vitamin B-12", "pg/mL", 211, 911, 0),
    ("vitamin_d", "Vitamin D", "Vitamin D (25-OH)", "ng/mL", 30, 100, 1),
    ("ferritin", "Ferritin", "Serum Ferritin", "ng/mL", 22, 322, 0),
    ("esr", "ESR", "ESR (Westergren)", "mm/hr", 0, 15, 0),
    ("crp", "CRP", "C-Reactive Protein", "mg/L", None, 5.0, 1),
]
# code, name, unit, low, high, decimals, factor to the canonical unit
INDIAN = [
    ("wbc", "Total Leucocyte Count", "/cumm", 4000, 10000, 0, 1e-3),
    ("wbc", "TLC", "cells/cu.mm", 4000, 11000, 0, 1e-3),
    ("platelets", "Platelet Count", "lakhs/cumm", 1.5, 4.1, 2, 100),
    ("platelets", "Platelet Count", "/cumm", 150000, 410000, 0, 1e-3),
    ("abs_eosinophils", "Absolute Eosinophil Count", "/cumm", 20, 500, 0, 1e-3),
    ("rbc", "RBC Count", "millions/cumm", 4.5, 5.5, 2, 1),
]
SI = [
    ("total_cholesterol", "Total Cholesterol", "mmol/L", None, 5.2, 1, 38.67),
    ("hdl", "HDL Cholesterol", "mmol/L", 1.0, None, 2, 38.67),
    ("fasting_glucose", "Fasting Glucose", "mmol/L", 3.9, 5.6, 1, 18.016),
    ("creatinine", "Creatinine", "umol/L", 62, 115, 0, 1 / 88.4),
    ("hemoglobin", "Haemoglobin", "g/L", 130, 170, 0, 0.1),
    ("total_bilirubin", "Total Bilirubin", "umol/L", 5, 21, 0, 1 / 17.1),
]
SEXED = ("hemoglobin", "hematocrit", "creatinine", "uric_acid", "ferritin", "rbc")
METHODS = ("Photometry", "CLIA", "Enzymatic", "ISE", "Calculated", "HPLC")
#: Kept inside the adult critical limits: these reports hold no emergency, so
#: any emergency the reader raises is false.
SAFE = {"hemoglobin": (8.5, 19), "hematocrit": (28, 56), "potassium": (3.0, 5.9),
        "sodium": (125, 154), "calcium": (7.2, 12.0), "fasting_glucose": (58, 300),
        "total_bilirubin": (0.1, 9), "creatinine": (0.3, 6)}


def number(value: float, places: int, grouped: bool = False) -> str:
    if grouped and value >= 1000:
        digits = f"{value:.0f}"
        if len(digits) <= 3:
            return digits
        head, tail = digits[:-3], digits[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        return ",".join([p for p in (head, *parts) if p] + [tail])
    return f"{value:.{places}f}"


def span(low, high, places, grouped=False, style="dash") -> str:
    if low is None:
        return f"{'Up to' if style == 'words' else '<'} {number(high, places, grouped)}"
    if high is None:
        return f"> {number(low, places, grouped)}"
    return f"{number(low, places, grouped)} - {number(high, places, grouped)}"


def draw_value(rng: random.Random, code, low, high, places, factor=1.0) -> float:
    """In range about half the time, otherwise out by up to 45 percent."""
    lo = low if low is not None else high * 0.45
    hi = high if high is not None else low * 1.9
    roll = rng.random()
    if roll < 0.52:
        v = rng.uniform(lo, hi)
    elif roll < 0.76 and lo > 0:
        v = lo * rng.uniform(0.62, 0.97)
    else:
        v = hi * rng.uniform(1.03, 1.45)
    if code in SAFE:
        a, b = SAFE[code]
        v = min(max(v * factor, a), b) / factor
    return round(v, places)


def truth(code, value, low, high, factor=1.0) -> dict:
    side = ("low" if low is not None and value < low else
            "high" if high is not None and value > high else "in")
    return {"code": code, "value": value * factor, "side": side,
            "low": low * factor if low is not None else None,
            "high": high * factor if high is not None else None}


def rows_for(layout: str, rng: random.Random) -> list[tuple[list[str], dict]]:
    """Each row as printed cells, with its right answer."""
    out = []
    if layout in ("Indian counts and lakhs", "SI units"):
        table = INDIAN if layout.startswith("Indian") else SI
        picked, seen = rng.sample(table, len(table)), set()
        for code, name, unit, low, high, dp, factor in picked:
            if code in seen:
                continue
            seen.add(code)
            big = layout.startswith("Indian")
            v = draw_value(rng, code, low, high, dp, factor)
            out.append(([name, number(v, dp, big), unit, span(low, high, dp, big)],
                        truth(code, v, low, high, factor)))
        extra = rng.sample([r for r in CONVENTIONAL if r[0] not in seen], 8)
    else:
        extra = rng.sample(CONVENTIONAL, 16)
    if layout == "Ranges for men and women":
        extra = [r for r in CONVENTIONAL if r[0] in SEXED] + rng.sample(
            [r for r in CONVENTIONAL if r[0] not in SEXED], 8)

    for code, short, long, unit, low, high, dp in extra:
        v = draw_value(rng, code, low, high, dp)
        val, rng_text, answer = number(v, dp), span(low, high, dp), truth(code, v, low, high)
        flag = {"low": "L", "high": "H", "in": ""}[answer["side"]]
        if layout == "Four plain columns":
            cells = [short, val, unit, rng_text]
        elif layout == "High and low flags":
            cells = [short, val, flag, unit, rng_text]
        elif layout == "Dotted leaders":
            cells = [short + " " + "." * 24, val, unit, span(low, high, dp, style="words")]
        elif layout == "Unit after the range":
            cells = [short, val, rng_text, unit]
        elif layout == "Unit before the result":
            cells = [short, unit, val, rng_text]
        elif layout == "Method column":
            cells = [short, rng.choice(METHODS), val, unit, rng_text]
        elif layout == "Long names, bracketed ranges":
            cells = [long, val, unit, f"({rng_text})"]
        elif layout == "Labelled normal range":
            cells = [short, val, unit, f"Normal: {rng_text}"]
        elif layout == "Ranges for men and women" and code in SEXED:
            f_low, f_high = (round(b * 0.88, dp) if b is not None else None for b in (low, high))
            cells = [short, val, unit, f"M: {rng_text} F: {span(f_low, f_high, dp)}"]
        else:
            cells = [short, val, unit, rng_text]
        out.append((cells, answer))
    return out


LAYOUTS = ("Four plain columns", "High and low flags", "Dotted leaders",
           "Unit after the range", "Unit before the result", "Method column",
           "Long names, bracketed ranges", "Labelled normal range",
           "Ranges for men and women", "Indian counts and lakhs", "SI units")


def generate(folder: Path) -> list[dict]:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    _, height = A4
    index = []
    for li, layout in enumerate(LAYOUTS):
        for n in range(PER_LAYOUT):
            rng = random.Random(SEED + li * 1000 + n)
            rows = rows_for(layout, rng)
            path = folder / f"{li:02d}_{n:02d}.pdf"
            c = canvas.Canvas(str(path), pagesize=A4)
            c.setFont("Helvetica-Bold", 13)
            c.drawString(40, height - 45, "Example Diagnostics")
            c.setFont("Helvetica", 8)
            c.drawString(40, height - 60, "Age/Sex: 41 Y / M     Collected On: 02/12/2026")
            c.drawString(40, height - 72, "Registered: 02/12/2026 09:14     Page 1 of 1")
            c.setFont("Helvetica-Bold", 8.5)
            c.drawString(40, height - 96, "TEST NAME")
            c.drawString(250, height - 96, "RESULT")
            y = height - 116
            columns = max(len(cells) for cells, _ in rows)
            xs = [40, 225, 300, 385, 470] if columns == 5 else [40, 245, 325, 405]
            c.setFont("Helvetica", 9)
            for cells, _ in rows:
                for x, cell in zip(xs, cells):
                    c.drawString(x, y, cell)
                y -= 17
            c.setFont("Helvetica-Oblique", 7.5)
            c.drawString(40, 60, "Results relate only to the sample tested. *** End of Report ***")
            c.save()
            index.append({"file": path.name, "layout": layout, "truth": [t for _, t in rows]})
    return index


def read_all(folder: Path, code: Path) -> dict[str, dict]:
    """Run a version of the package over every PDF, in its own process."""
    worker = r'''
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from labexplain import extract
from labexplain.classify import classify
out = {}
for pdf in sorted(Path(sys.argv[2]).glob("*.pdf")):
    if hasattr(extract, "read_pdf"):
        got = extract.read_pdf(pdf); rows, unread = got.rows, len(got.unread)
    else:
        rows, unread = extract.extract_raw_results(pdf), 0
    found, refused = {}, unread
    for raw in rows:
        obs, why = extract.to_observation(raw)
        if obs is None:
            refused += 1; continue
        f = classify(obs); ref = obs.ref
        found.setdefault(obs.code, {"value": obs.value, "tier": f.tier.value, "direction": f.direction,
            "low": ref.low if ref else None, "high": ref.high if ref else None})
    out[pdf.name] = {"found": found, "refused": refused}
print(json.dumps(out))
'''
    done = subprocess.run([sys.executable, "-I", "-c", worker, str(code), str(folder)],
                          capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def close(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= 0.005 * max(abs(a), abs(b), 1e-9)


def score(index: list[dict], got: dict[str, dict]) -> tuple[Counter, dict[str, float], list]:
    total, per, bad = Counter(), {}, []
    layout_right: Counter = Counter()
    layout_rows: Counter = Counter()
    for report in index:
        result = got[report["file"]]
        absent = 0
        for t in report["truth"]:
            layout_rows[report["layout"]] += 1
            f = result["found"].get(t["code"])
            if f is None:
                absent += 1
                continue
            if f["tier"] == "critical":
                total["false_critical"] += 1
            if f["tier"] == "unknown":
                total["refused"] += 1
                continue
            outside = f["tier"] == "out_of_range"
            same_side = outside == (t["side"] != "in") and (
                not outside or f["direction"] == t["side"])
            if (same_side and close(f["value"], t["value"]) and close(f["low"], t["low"])
                    and close(f["high"], t["high"])):
                total["right"] += 1
                layout_right[report["layout"]] += 1
            else:
                total["wrong"] += 1
                bad.append((report["layout"], t, f))
        refused = min(absent, result["refused"])
        total["refused"] += refused
        total["missed"] += absent - refused
    for name in LAYOUTS:
        per[name] = layout_right[name] / layout_rows[name]
    return total, per, bad


def checkout(commit: str, folder: Path) -> Path:
    data = subprocess.run(["git", "archive", "--format=tar", commit, "labexplain"],
                          cwd=ROOT, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(folder, filter="data")
    return folder


def main() -> int:
    args = argparse.ArgumentParser(description="Measure the reader on synthetic reports")
    args.add_argument("--first", metavar="COMMIT")
    args.add_argument("--write", action="store_true")
    opt = args.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        pdfs = Path(tmp) / "pdfs"
        pdfs.mkdir()
        index = generate(pdfs)
        now, now_per, bad = score(index, read_all(pdfs, ROOT))
        first, first_per = None, {}
        if opt.first:
            first, first_per, _ = score(index, read_all(pdfs, checkout(opt.first, Path(tmp) / "old")))

    keys = ("right", "refused", "missed", "wrong", "false_critical")
    rows = sum(len(r["truth"]) for r in index)
    print(f"{len(index)} reports, {rows} results, {len(LAYOUTS)} layouts")
    print(f"{'':16}" + "".join(f"{k:>16}" for k in keys))
    if first:
        print(f"{'first version':16}" + "".join(f"{first[k]:>16}" for k in keys))
    print(f"{'now':16}" + "".join(f"{now[k]:>16}" for k in keys))
    for name in LAYOUTS:
        before = f"{first_per[name]:8.1%}" if first else ""
        print(f"  {name:32}{before}{now_per[name]:8.1%}")
    for layout, t, f in bad[:12]:
        print("  wrong:", layout, t, f)

    if opt.write:
        if not first:
            raise SystemExit("--write needs --first, because the page compares the two")
        OUT.write_text(json.dumps({
            "reports": len(index), "rows": rows, "seed": SEED, "first_commit": opt.first,
            "first": {k: first[k] for k in keys}, "now": {k: now[k] for k in keys},
            "layouts": [{"name": n, "rows": sum(len(r["truth"]) for r in index if r["layout"] == n),
                         "first": round(first_per[n], 4), "now": round(now_per[n], 4)}
                        for n in LAYOUTS]}, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}")
    return 1 if now["wrong"] or now["false_critical"] or now["missed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
